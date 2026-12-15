package source

import (
	"context"
	"errors"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestWithSnapshot(t *testing.T) {
	ctx := context.Background()
	repo := t.TempDir()
	runGit := func(args ...string) string {
		t.Helper()
		out, err := git(ctx, repo, args...)
		if err != nil {
			t.Fatal(err)
		}
		return strings.TrimSpace(out)
	}
	write := func(dir, body string) error {
		return os.WriteFile(filepath.Join(dir, "fixture.go"), []byte(body), 0o644)
	}
	runGit("init", "--quiet")
	runGit("config", "user.name", "Fixture")
	runGit("config", "user.email", "fixture@example.invalid")
	runGit("config", "commit.gpgsign", "false")
	if err := write(repo, "package fixture // original\n"); err != nil {
		t.Fatal(err)
	}
	runGit("add", "fixture.go")
	runGit("commit", "--quiet", "-m", "fixture")
	pin := runGit("rev-parse", "HEAD")

	if err := write(repo, "package fixture // later\n"); err != nil {
		t.Fatal(err)
	}
	runGit("commit", "--quiet", "-am", "later revision")
	// Minimal Git installations may have no templates or info directory.
	info := filepath.Join(repo, ".git", "info")
	if err := os.MkdirAll(info, 0755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(info, "attributes"), []byte("*.go export-ignore\n"), 0644); err != nil {
		t.Fatal(err)
	}
	t.Setenv("GIT_DIR", filepath.Join(repo, ".git"))
	t.Setenv("GIT_WORK_TREE", repo)
	if err := WithSnapshot(ctx, t.TempDir(), pin, func(string) error { return nil }); err == nil {
		t.Fatal("accepted redirected non-repository")
	}
	var snapshot string
	errCallback := errors.New("body failed")
	err := WithSnapshot(ctx, repo, pin, func(dir string) error {
		snapshot = dir
		data, err := os.ReadFile(filepath.Join(dir, "fixture.go"))
		if err != nil {
			t.Error(err)
		} else if string(data) != "package fixture // original\n" {
			t.Errorf("incorrect archive content: %q", data)
		}
		if err := write(repo, "package fixture // changed during run\n"); err != nil {
			t.Error(err)
		}
		return errCallback
	})
	if !errors.Is(err, errCallback) || !strings.Contains(err.Error(), "source worktree") {
		t.Fatalf("expected failure and dirty worktree detection, got %v", err)
	}
	if snapshot == "" {
		t.Fatal("fixture callback did not run")
	}
	if _, err := os.Stat(snapshot); !os.IsNotExist(err) {
		t.Errorf("temporary archive survived: %v", err)
	}
	if err := WithSnapshot(ctx, repo, pin, func(string) error {
		t.Error("ran callback for a dirty worktree")
		return nil
	}); err == nil {
		t.Error("accepted dirty worktree")
	}
}
