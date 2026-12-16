package census

import (
	"context"
	"os"
	"path/filepath"
	"slices"
	"testing"
)

func TestReadonlyReachability(t *testing.T) {
	dir := t.TempDir()
	for path, src := range map[string]string{
		"go.mod": "module treedb.dev\n\ngo 1.26\n",
		"dep/api.go": `package dep
type T struct{ B []byte }
func(t *T) Lookup(i int)(int,bool,error){return i,true,nil}
func Id[V any](x V)V { return x }
func unused(){}`,
		"readonly/main.go": `package readonly
import "treedb.dev/dep"
func Open(x interface{ Close() error }, t *dep.T) { x.Close(); t.Lookup(dep.Id(1)); cycle() }
func cycle(){cycle()}`,
		"readonly/skip_test.go": "package readonly\nfunc TestOnly(){}",
		"other/skip.go":         "package other\nfunc Outside(){}",
	} {
		dest := filepath.Join(dir, path)
		if err := os.MkdirAll(filepath.Dir(dest), 0755); err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(dest, []byte(src), 0644); err != nil {
			t.Fatal(err)
		}
	}
	g, err := Readonly(context.Background(), dir)
	if err != nil {
		t.Fatal(err)
	}
	const root = "treedb.dev/readonly."
	if len(g.Functions) != 5 || len(g.Packages) != 2 {
		t.Fatal(g)
	}
	f := g.Functions[root+"Open"]
	if f.Features[dynamicCall] == 0 || !slices.Equal(f.Calls, []string{"treedb.dev/dep.Id", "treedb.dev/dep.T.Lookup", root + "cycle"}) {
		t.Fatal(f)
	}
	if !slices.Equal(g.Functions[root+"cycle"].Calls, []string{root + "cycle"}) {
		t.Fatal("lost recursive edge")
	}
	m := g.Functions["treedb.dev/dep.T.Lookup"]
	if m.Export != "T.Lookup" || m.Features["general tuple"] == 0 || m.Features["slice field"] == 0 {
		t.Fatal(m)
	}
}
