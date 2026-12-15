// Package census inventories functions in Go's selected, type-checked source.
package census

import (
	"context"
	"fmt"
	"go/ast"
	"go/token"
	"go/types"
	"os"
	"os/exec"
	"path/filepath"
	"sort"
	"strings"

	"golang.org/x/tools/go/packages"
)

const SchemaVersion = 1

type Build struct {
	GOOS         string   `json:"goos"`
	GOARCH       string   `json:"goarch"`
	GOAMD64      string   `json:"goamd64"`
	CGOEnabled   bool     `json:"cgo_enabled"`
	BuildTags    []string `json:"build_tags"`
	Pattern      string   `json:"pattern"`
	GoVersion    string   `json:"go_version"`
	Tests        bool     `json:"tests"`
	Module       string   `json:"module"`
	PackageCount int      `json:"package_count"`
}

type Location struct {
	File   string `json:"file"`
	Line   int    `json:"line"`
	Column int    `json:"column"`
}

type Reason struct {
	Class    string   `json:"class"`
	Location Location `json:"location"`
	Detail   string   `json:"detail"`
}

type Function struct {
	ID             string   `json:"id"`
	Package        string   `json:"package"`
	Location       Location `json:"location"`
	DirectEligible bool     `json:"direct_eligible"`
	DirectReasons  []Reason `json:"direct_reasons"`
}

type Report struct {
	SchemaVersion    int        `json:"schema_version"`
	Analysis         string     `json:"analysis"`
	CompilerRevision string     `json:"compiler_revision"`
	EngineRevision   string     `json:"engine_revision"`
	Build            Build      `json:"build"`
	Denominator      int        `json:"declared_functions"`
	DirectEligible   int        `json:"direct_eligible_functions"`
	Functions        []Function `json:"functions"`
}

type declaration struct {
	pkg  *packages.Package
	decl *ast.FuncDecl
}

type inventory struct {
	report       Report
	declarations []declaration
}

// Scan inventories declared functions and methods from the selected module.
func Scan(ctx context.Context, dir, engine, compiler string) (Report, error) {
	result, err := load(ctx, dir, engine, compiler)
	return result.report, err
}

func load(ctx context.Context, dir, engine, compiler string) (inventory, error) {
	dir, err := filepath.Abs(dir)
	if err != nil {
		return inventory{}, err
	}
	build := Build{GOOS: "linux", GOARCH: "amd64", GOAMD64: "v1", BuildTags: []string{}, Pattern: "./..."}
	cfg := &packages.Config{
		Context: ctx,
		Dir:     dir,
		Mode:    packages.LoadSyntax | packages.NeedModule,
		Env: append(os.Environ(),
			"GOOS="+build.GOOS, "GOARCH="+build.GOARCH, "GOAMD64="+build.GOAMD64,
			"CGO_ENABLED=0", "GOFLAGS=-mod=readonly -trimpath", "GOENV=off", "GOWORK=off",
			"GOEXPERIMENT=", "GOPACKAGESDRIVER=off"),
	}
	version := exec.CommandContext(ctx, "go", "env", "GOVERSION")
	version.Dir, version.Env = cfg.Dir, cfg.Env
	out, err := version.CombinedOutput()
	if err != nil {
		return inventory{}, fmt.Errorf("go env GOVERSION: %w: %s", err, out)
	}
	build.GoVersion = strings.TrimSpace(string(out))

	pkgs, err := packages.Load(cfg, build.Pattern)
	if err != nil {
		return inventory{}, fmt.Errorf("load %s: %w", build.Pattern, err)
	}
	// go list ./... can include directories containing only _test.go files.
	// Drop empty entries only when no load error would be hidden.
	selected := pkgs[:0]
	for _, pkg := range pkgs {
		if len(pkg.GoFiles) > 0 || len(pkg.CompiledGoFiles) > 0 || len(pkg.Errors) > 0 || pkg.IllTyped {
			selected = append(selected, pkg)
		}
	}
	pkgs = selected
	if err := checkPackages(pkgs); err != nil {
		return inventory{}, err
	}
	build.Module = pkgs[0].Module.Path
	build.PackageCount = len(pkgs)
	var declarations []declaration
	for _, pkg := range pkgs {
		for _, file := range pkg.Syntax {
			for _, node := range file.Decls {
				if decl, ok := node.(*ast.FuncDecl); ok {
					declarations = append(declarations, declaration{pkg: pkg, decl: decl})
				}
			}
		}
	}
	for _, decl := range declarations {
		if _, ok := decl.pkg.TypesInfo.Defs[decl.decl.Name].(*types.Func); !ok {
			return inventory{}, fmt.Errorf("no typed function for %s", decl.decl.Name)
		}
	}
	sort.Slice(declarations, func(i, j int) bool { return declarations[i].id(dir) < declarations[j].id(dir) })
	report := Report{
		SchemaVersion:    SchemaVersion,
		Analysis:         "static-goany-syntax-estimate",
		EngineRevision:   engine,
		CompilerRevision: compiler,
		Build:            build,
		Denominator:      len(declarations),
		Functions:        make([]Function, 0, len(declarations)),
	}
	for _, decl := range declarations {
		id := decl.id(dir)
		if len(report.Functions) > 0 && report.Functions[len(report.Functions)-1].ID == id {
			return inventory{}, fmt.Errorf("duplicate function ID %q", id)
		}
		reasons := directReasons(dir, decl)
		report.Functions = append(report.Functions, Function{
			ID: id, Package: decl.pkg.PkgPath, Location: locate(dir, decl.pkg.Fset, decl.decl.Pos()),
			DirectEligible: len(reasons) == 0, DirectReasons: reasons,
		})
		if len(reasons) == 0 {
			report.DirectEligible++
		}
	}
	return inventory{report: report, declarations: declarations}, nil
}

func checkPackages(pkgs []*packages.Package) error {
	if len(pkgs) == 0 {
		return fmt.Errorf("no Go packages selected")
	}
	var problems []string
	packages.Visit(pkgs, nil, func(pkg *packages.Package) {
		for _, problem := range pkg.Errors {
			problems = append(problems, pkg.ID+": "+problem.Error())
		}
	})
	if len(problems) > 0 {
		sort.Strings(problems)
		return fmt.Errorf("Go package load failed:\n%s", strings.Join(problems, "\n"))
	}
	for _, pkg := range pkgs {
		if pkg.Module == nil || !pkg.Module.Main || pkg.Module.Path != pkgs[0].Module.Path {
			return fmt.Errorf("selected package %q is outside the main module", pkg.PkgPath)
		}
		if pkg.IllTyped || pkg.Fset == nil || pkg.TypesInfo == nil || len(pkg.Syntax) == 0 {
			return fmt.Errorf("selected package %q lacks well-typed source", pkg.PkgPath)
		}
	}
	return nil
}

func (d declaration) id(dir string) string {
	f := d.pkg.TypesInfo.Defs[d.decl.Name].(*types.Func)
	id := functionID(f)
	if f.Name() == "_" || (f.Name() == "init" && d.decl.Recv == nil) {
		pos := locate(dir, d.pkg.Fset, d.decl.Pos())
		return fmt.Sprintf("%s@%s:%d:%d", id, pos.File, pos.Line, pos.Column)
	}
	return id
}

func functionID(f *types.Func) string {
	f = f.Origin()
	name := f.Name()
	recv := f.Signature().Recv()
	if recv != nil {
		typ := types.Unalias(recv.Type())
		if ptr, ok := typ.(*types.Pointer); ok {
			typ = types.Unalias(ptr.Elem())
		}
		if named, ok := typ.(*types.Named); ok {
			name = named.Obj().Name() + "." + name
		}
	}
	return f.Pkg().Path() + "." + name
}

func locate(dir string, fset *token.FileSet, pos token.Pos) Location {
	physical := fset.PositionFor(pos, false)
	name, err := filepath.Rel(dir, physical.Filename)
	if err != nil {
		name = physical.Filename
	}
	return Location{File: filepath.ToSlash(name), Line: physical.Line, Column: physical.Column}
}
