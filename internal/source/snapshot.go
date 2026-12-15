// Package source stages immutable inputs without editing the source checkout.
package source

import (
	"archive/tar"
	"bytes"
	"context"
	"errors"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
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
	cmd.Env = append(os.Environ(), "GIT_OPTIONAL_LOCKS=0", "GIT_NO_REPLACE_OBJECTS=1")
	return cmd
}

func git(ctx context.Context, repo string, args ...string) (string, error) {
	out, err := gitCommand(ctx, repo, args...).CombinedOutput()
	if err != nil {
		return "", fmt.Errorf("git %s in %s: %w: %s", args[0], repo, err, out)
	}
	return string(out), nil
}

func archive(ctx context.Context, repo, sha, dir string) error {
	cmd := gitCommand(ctx, repo, "archive", "--format=tar", sha)
	var stderr bytes.Buffer
	cmd.Stderr = &stderr
	out, err := cmd.StdoutPipe()
	if err != nil {
		return err
	}
	if err := cmd.Start(); err != nil {
		return err
	}
	unpackErr := unpack(out, dir)
	if unpackErr != nil {
		_ = out.Close()
	}
	if err := cmd.Wait(); err != nil && unpackErr == nil {
		return fmt.Errorf("git archive %s: %w: %s", sha, err, &stderr)
	}
	return unpackErr
}

func unpack(src io.Reader, dir string) error {
	archive := tar.NewReader(src)
	for {
		entry, err := archive.Next()
		if errors.Is(err, io.EOF) {
			// Drain Git's trailing tar record padding before waiting for Git.
			_, err = io.Copy(io.Discard, src)
			return err
		}
		if err != nil {
			return err
		}
		name := filepath.FromSlash(entry.Name)
		if !filepath.IsLocal(name) {
			return fmt.Errorf("unsafe archive path %q", entry.Name)
		}
		path := filepath.Join(dir, name)
		switch entry.Typeflag {
		case tar.TypeXGlobalHeader:
			// Git stores the commit ID here. This is archive metadata.
			continue
		case tar.TypeDir:
			err = os.MkdirAll(path, 0o755)
		case tar.TypeReg:
			err = unpackFile(archive, path, os.FileMode(entry.Mode)&0o777)
		default:
			err = fmt.Errorf("archive entry %q has unsupported type %q", entry.Name, entry.Typeflag)
		}
		if err != nil {
			return err
		}
	}
}

func unpackFile(r io.Reader, path string, mode os.FileMode) error {
	if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
		return err
	}
	file, err := os.OpenFile(path, os.O_WRONLY|os.O_CREATE|os.O_EXCL, mode)
	if err != nil {
		return err
	}
	_, copyErr := io.Copy(file, r)
	return errors.Join(copyErr, file.Close())
}
