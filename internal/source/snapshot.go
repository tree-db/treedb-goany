// Package source stages immutable inputs without editing the source checkout.
package source

import (
	"bufio"
	"bytes"
	"context"
	"errors"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"
)

// WithSnapshot invokes use with a temporary archive of sha from a clean Git
// worktree. It checks the worktree again even when use fails.
func WithSnapshot(ctx context.Context, repo, sha string, use func(dir string) error) (err error) {
	head, err := cleanHead(ctx, repo)
	if err != nil {
		return err
	}
	defer func() {
		// Check the source even if the caller canceled the analysis.
		after, checkErr := cleanHead(context.WithoutCancel(ctx), repo)
		if checkErr == nil && after != head {
			checkErr = fmt.Errorf("source HEAD changed from %s to %s", head, after)
		}
		err = errors.Join(err, checkErr)
	}()

	commit, err := git(ctx, repo, "rev-parse", "--verify", "--end-of-options", sha+"^{commit}")
	if err != nil {
		return err
	}
	if strings.TrimSpace(commit) != sha {
		return fmt.Errorf("archive input must be a full commit ID, got %q", sha)
	}

	dir, err := os.MkdirTemp("", "treedb-goany-source-")
	if err != nil {
		return err
	}
	defer func() { err = errors.Join(err, os.RemoveAll(dir)) }()
	if err = archive(ctx, repo, sha, dir); err != nil {
		return err
	}
	return use(dir)
}

func cleanHead(ctx context.Context, repo string) (string, error) {
	prefix, err := git(ctx, repo, "rev-parse", "--show-prefix")
	if err != nil {
		return "", err
	}
	if strings.TrimSpace(prefix) != "" {
		return "", fmt.Errorf("%s must be the root of a Git worktree", repo)
	}
	status, err := git(ctx, repo, "status", "--porcelain=v1", "--untracked-files=all", "--ignore-submodules=none")
	if err != nil {
		return "", err
	}
	if status != "" {
		return "", fmt.Errorf("source worktree %s is dirty:\n%s", repo, status)
	}
	head, err := git(ctx, repo, "rev-parse", "--verify", "HEAD")
	return strings.TrimSpace(head), err
}

func gitCommand(ctx context.Context, repo string, args ...string) *exec.Cmd {
	cmd := exec.CommandContext(ctx, "git", args...)
	cmd.Dir = repo
	for _, entry := range os.Environ() {
		if !strings.HasPrefix(entry, "GIT_") {
			cmd.Env = append(cmd.Env, entry)
		}
	}
	cmd.Env = append(cmd.Env, "GIT_OPTIONAL_LOCKS=0", "GIT_NO_REPLACE_OBJECTS=1")
	return cmd
}

func git(ctx context.Context, repo string, args ...string) (string, error) {
	cmd := gitCommand(ctx, repo, args...)
	var stderr bytes.Buffer
	cmd.Stderr = &stderr
	out, err := cmd.Output()
	if err != nil {
		return "", fmt.Errorf("git %s in %s: %w: %s", args[0], repo, err, &stderr)
	}
	return string(out), nil
}

// Read blobs directly. git archive honors local export-ignore and export-subst
// attributes, so a clean checkout alone cannot guarantee reproducible bytes.
func archive(ctx context.Context, repo, sha, dir string) error {
	listing, err := git(ctx, repo, "ls-tree", "-rz", "--full-tree", sha)
	if err != nil {
		return err
	}
	type file struct {
		path, id string
		mode     os.FileMode
	}
	var files []file
	var ids strings.Builder
	for record := range strings.SplitSeq(listing, "\x00") {
		if record == "" {
			continue
		}
		header, name, ok := strings.Cut(record, "\t")
		fields := strings.Fields(header)
		if !ok || len(fields) != 3 || fields[1] != "blob" || !filepath.IsLocal(filepath.FromSlash(name)) {
			return fmt.Errorf("unsupported tree entry %q", record)
		}
		var mode os.FileMode
		switch fields[0] {
		case "100644":
			mode = 0644
		case "100755":
			mode = 0755
		default:
			return fmt.Errorf("unsupported mode %s for %q", fields[0], name)
		}
		files = append(files, file{filepath.Join(dir, filepath.FromSlash(name)), fields[2], mode})
		ids.WriteString(fields[2] + "\n")
	}
	cmd := gitCommand(ctx, repo, "cat-file", "--batch")
	cmd.Stdin = strings.NewReader(ids.String())
	var stderr bytes.Buffer
	cmd.Stderr = &stderr
	out, err := cmd.StdoutPipe()
	if err != nil {
		return err
	}
	if err = cmd.Start(); err != nil {
		return err
	}
	defer func() {
		if cmd.ProcessState == nil {
			out.Close()
			cmd.Wait()
		}
	}()
	r := bufio.NewReader(out)
	for _, f := range files {
		header, err := r.ReadString('\n')
		if err != nil {
			return fmt.Errorf("reading %s: %w", f.id, err)
		}
		fields := strings.Fields(header)
		if len(fields) != 3 || fields[0] != f.id || fields[1] != "blob" {
			return fmt.Errorf("invalid blob header %q", header)
		}
		size, err := strconv.ParseInt(fields[2], 10, 64)
		if err != nil || size < 0 {
			return fmt.Errorf("invalid blob size %q", fields[2])
		}
		if err := os.MkdirAll(filepath.Dir(f.path), 0755); err != nil {
			return err
		}
		dest, err := os.OpenFile(f.path, os.O_WRONLY|os.O_CREATE|os.O_EXCL, f.mode)
		if err != nil {
			return err
		}
		_, err = io.CopyN(dest, r, size)
		if err = errors.Join(err, dest.Close()); err != nil {
			return err
		}
		if b, err := r.ReadByte(); err != nil || b != '\n' {
			return fmt.Errorf("missing terminator after %s", f.id)
		}
	}
	if err = cmd.Wait(); err != nil {
		return fmt.Errorf("git cat-file: %w: %s", err, &stderr)
	}
	return nil
}
