package census

import (
	"context"
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func writeFixture(t *testing.T, files map[string]string) string {
	t.Helper()
	dir := t.TempDir()
	files["go.mod"] = "module example.org/fixture\n\ngo 1.26.0\n"
	for name, text := range files {
		path := filepath.Join(dir, name)
		if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(path, []byte(text), 0o644); err != nil {
			t.Fatal(err)
		}
	}
	return dir
}

func TestCensusSelectionAndDirectReasons(t *testing.T) {
	t.Setenv("GOOS", "darwin")
	t.Setenv("GOARCH", "arm64")
	t.Setenv("CGO_ENABLED", "1")
	t.Setenv("GOFLAGS", "-tags=censusextra")
	dir := writeFixture(t, map[string]string{
		"fixture_linux_amd64.go": `package fixture
type A struct{}
func (A) Same() [2]byte { return [2]byte{} }
type B struct{}
func (*B) Same(c chan int) { c <- 3 }
func Asm()
func Starts() { go Clean() }
func Clean() []byte { return []byte{3} }
func init() {}
func init() {}
`,
		"fixture_darwin.go": "package fixture\nfunc OtherOS() {}\n",
		"fixture_arm64.go":  "package fixture\nfunc OtherArch() {}\n",
		"only/only_test.go": "package only\nfunc TestOnly() {}\n",
		"fixture_test.go":   "package fixture\nfunc IgnoreTest() {}\n",
		"extra.go":          "//go:build censusextra\n\npackage fixture\nfunc WithTag() {}\n",
		"cgo.go":            "package fixture\nimport \"C\"\nfunc Foreign() {}\n",
		"asm_amd64.s":       "#include \"textflag.h\"\nTEXT ·Asm(SB),NOSPLIT,$0-0\n\tRET\n",
	})
	report, err := Scan(context.Background(), dir, "engine", "compiler")
	if err != nil {
		t.Fatal(err)
	}
	if report.Build.PackageCount != 1 || report.Denominator != 7 || report.DirectEligible != 3 {
		t.Fatalf("wrong counts: %d declared, %d clean", report.Denominator, report.DirectEligible)
	}
	if report.Build.GOOS != "linux" || report.Build.GOARCH != "amd64" || report.Build.CGOEnabled || len(report.Build.BuildTags) != 0 || report.Build.Tests {
		t.Fatalf("wrong build selection: %#v", report.Build)
	}
	prefix := "example.org/fixture."
	want := map[string]string{"A.Same": fixedArray, "B.Same": channel, "Asm": bodyless, "Starts": goroutine, "Clean": ""}
	for _, f := range report.Functions {
		name := strings.TrimPrefix(f.ID, prefix)
		if f.Location.File != "fixture_linux_amd64.go" || f.Location.Line <= 0 || f.Location.Column <= 0 {
			t.Fatalf("unexpected location for %s: %#v", f.ID, f.Location)
		}
		if strings.HasPrefix(name, "init@") {
			continue
		}
		class, ok := want[name]
		if !ok {
			t.Fatalf("unexpected function %s", f.ID)
		}
		delete(want, name)
		if class == "" {
			if len(f.DirectReasons) != 0 || !f.DirectEligible {
				t.Fatalf("clean function reported as blocked: %#v", f)
			}
			continue
		}
		if len(f.DirectReasons) == 0 || f.DirectReasons[0].Class != class || f.DirectEligible {
			t.Fatalf("incorrect reasons for %s: %#v", f.ID, f.DirectReasons)
		}
	}
	if len(want) != 0 {
		t.Fatalf("missing functions: %v", want)
	}

	again, err := Scan(context.Background(), dir, "engine", "compiler")
	if err != nil {
		t.Fatal(err)
	}
	firstJSON, err := json.Marshal(report)
	if err != nil {
		t.Fatal(err)
	}
	secondJSON, err := json.Marshal(again)
	if err != nil {
		t.Fatal(err)
	}
	if string(firstJSON) != string(secondJSON) {
		t.Fatal("repeated census did not serialize identically")
	}
}

func TestCensusFailsOnTypeError(t *testing.T) {
	dir := writeFixture(t, map[string]string{"broken.go": "package fixture\nfunc Broken() int { return undefined() }\n"})
	if _, err := Scan(context.Background(), dir, "engine", "compiler"); err == nil || !strings.Contains(err.Error(), "undefined") {
		t.Fatalf("expected type error, got %v", err)
	}
}
