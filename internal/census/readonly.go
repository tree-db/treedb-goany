package census

import (
	"context"
	"fmt"
	"go/ast"
	"go/token"
	"go/types"
	"os"
	"path/filepath"
	"sort"
	"strings"

	"golang.org/x/tools/go/packages"
)

type ReadGraph struct {
	Packages  map[string]ReadPackage
	Functions map[string]*ReadFunction
}
type ReadPackage struct {
	Group   string
	Imports []string
	Files   int
}
type ReadFunction struct {
	Package, File string
	Line          int
	Export        string
	Calls         []string
	// First line of each feature in this declaration, including nested literals.
	Features map[string]int
}

// Readonly inventories all declarations, including dependencies outside the
// module. The driver records the immutable revision used to populate dir.
func Readonly(ctx context.Context, dir string) (ReadGraph, error) {
	g := ReadGraph{map[string]ReadPackage{}, map[string]*ReadFunction{}}
	roots, err := packages.Load(&packages.Config{Context: ctx, Dir: dir,
		Mode: packages.LoadAllSyntax | packages.NeedModule,
		Env:  append(os.Environ(), "GOOS=linux", "GOARCH=amd64", "GOAMD64=v1", "CGO_ENABLED=0", "GOWORK=off", "GOENV=off", "GOFLAGS=-mod=readonly -trimpath", "GOEXPERIMENT=", "GOPACKAGESDRIVER=off")}, "./readonly")
	if err != nil {
		return g, err
	}
	if len(roots) != 1 || roots[0].PkgPath != "treedb.dev/readonly" {
		return g, fmt.Errorf("expected treedb.dev/readonly root")
	}
	packages.Visit(roots, nil, func(p *packages.Package) {
		if err != nil {
			return
		}
		if p.IllTyped || len(p.Errors) > 0 || p.TypesInfo == nil || len(p.Syntax) != len(p.CompiledGoFiles) {
			err = fmt.Errorf("incomplete typed package %s: %v", p.PkgPath, p.Errors)
			return
		}
		group := "stdlib"
		if p.Module != nil {
			group = "external"
			if p.Module.Main {
				group = "engine"
			}
		}
		desc := ReadPackage{Group: group, Files: len(p.Syntax), Imports: []string{}}
		for path := range p.Imports {
			desc.Imports = append(desc.Imports, path)
		}
		sort.Strings(desc.Imports)
		g.Packages[p.PkgPath] = desc
		for _, file := range p.Syntax {
			for _, node := range file.Decls {
				d, ok := node.(*ast.FuncDecl)
				if !ok {
					continue
				}
				obj, ok := p.TypesInfo.Defs[d.Name].(*types.Func)
				if !ok {
					err = fmt.Errorf("missing function in %s: %s", p.PkgPath, d.Name)
					return
				}
				id := functionID(obj)
				at := p.Fset.PositionFor(d.Pos(), false)
				base := filepath.Base(at.Filename)
				if obj.Name() == "_" || obj.Name() == "init" && d.Recv == nil {
					id += fmt.Sprintf("@%s:%d:%d", base, at.Line, at.Column)
				}
				if g.Functions[id] != nil {
					err = fmt.Errorf("duplicate declaration %s", id)
					return
				}
				f := &ReadFunction{Package: p.PkgPath, File: base, Line: at.Line, Features: map[string]int{}, Calls: []string{}}
				name := strings.TrimPrefix(id, p.PkgPath+".")
				if obj.Exported() && token.IsExported(name) {
					f.Export = name
				}
				f.inspect(p, d, obj.Signature())
				g.Functions[id] = f
			}
		}
	})
	return g, err
}

func (f *ReadFunction) inspect(p *packages.Package, d *ast.FuncDecl, sig *types.Signature) {
	add := func(feature string, pos token.Pos) {
		line := p.Fset.PositionFor(pos, false).Line
		if old, ok := f.Features[feature]; !ok || old > line {
			f.Features[feature] = line
		}
	}
	if d.Body == nil {
		add("bodyless", d.Pos())
	}
	shape := func(t types.Type) { recordShape(t, p.Types, "parameter", func(k string) { add(k, d.Pos()) }) }
	for i := 0; i < sig.Params().Len(); i++ {
		shape(sig.Params().At(i).Type())
	}
	if sig.Recv() != nil {
		t := sig.Recv().Type()
		if ptr, ok := t.(*types.Pointer); ok {
			t = ptr.Elem()
		}
		shape(t)
		add("method", d.Pos())
		if _, ok := sig.Recv().Type().(*types.Pointer); ok {
			add("pointer receiver", d.Pos())
		}
	}
	if sig.TypeParams().Len()+sig.RecvTypeParams().Len() > 0 {
		add("generics", d.Pos())
	}
	if sig.Variadic() {
		add("variadic", d.Pos())
	}
	results := sig.Results()
	if results.Len() > 1 {
		add("multiple results", d.Pos())
	}
	if results.Len() > 2 || results.Len() == 2 && !types.Identical(results.At(1).Type(), types.Universe.Lookup("error").Type()) {
		add("general tuple", d.Pos())
	}
	for i := 0; i < results.Len(); i++ {
		v := results.At(i)
		if v.Name() != "" {
			add("named results", d.Pos())
		}
		if !types.Identical(v.Type(), types.Universe.Lookup("error").Type()) {
			recordShape(v.Type(), p.Types, "result", func(k string) { add(k, d.Pos()) })
		} else if results.Len() == 1 {
			add("standalone error", d.Pos())
		}
	}
	info := p.TypesInfo
	seen := map[string]bool{}
	ast.Inspect(d, func(n ast.Node) bool {
		if n == nil {
			return false
		}
		mark := func(k string) { add(k, n.Pos()) }
		if expr := invocation(info, n); expr != nil {
			fn, boundary := callTarget(info, expr)
			if boundary != nil {
				mark(boundary.Class)
			} else if fn != nil {
				id := functionID(fn)
				if !seen[id] {
					seen[id] = true
					f.Calls = append(f.Calls, id)
				}
				if fn.Pkg() == p.Types {
					params := fn.Signature().Params()
					for i := 0; i < params.Len(); i++ {
						if types.Identical(params.At(i).Type(), types.NewSlice(types.Typ[types.Byte])) {
							mark("slice forwarding")
						}
					}
				}
				if fn.Pkg() != p.Types {
					if strings.HasPrefix(fn.Pkg().Path(), "treedb.dev/") {
						mark("cross-package call")
					} else {
						mark("dependency call")
					}
				}
			}
		}
		switch x := n.(type) {
		case *ast.BinaryExpr:
			if (x.Op == token.QUO || x.Op == token.REM) && info.Types[x].Value == nil {
				mark("division")
			}
		case *ast.ForStmt, *ast.RangeStmt:
			mark("loop")
		case *ast.SwitchStmt:
			mark("switch")
		case *ast.IfStmt:
			if x.Else != nil {
				mark("else")
			}
			if x.Init != nil {
				mark("if initializer")
			}
		case *ast.FuncLit:
			mark("closure")
		case *ast.DeferStmt:
			mark("defer")
		case *ast.GoStmt:
			mark("goroutine")
		case *ast.TypeAssertExpr, *ast.TypeSwitchStmt:
			mark("type assertion")
		case *ast.SliceExpr:
			mark("reslice")
		case *ast.UnaryExpr:
			if x.Op == token.AND {
				mark("address taken")
			}
		case *ast.AssignStmt:
			if len(x.Lhs) > 1 {
				mark("parallel assignment")
			}
		case *ast.Ident:
			obj := info.ObjectOf(x)
			if v, ok := obj.(*types.Var); ok && v.Pkg() != nil && v.Parent() == v.Pkg().Scope() {
				mark("package variable")
			}
			if b, ok := obj.(*types.Builtin); ok {
				mark("builtin " + b.Name())
			}
			if _, ok := info.Instances[x]; ok {
				mark("generics")
			}
		}
		if e, ok := n.(ast.Expr); ok {
			if t := info.TypeOf(e); t != nil {
				switch t.Underlying().(type) {
				case *types.Basic:
					if t.Underlying().(*types.Basic).Kind() == types.UnsafePointer {
						mark("unsafe pointer")
					}
				case *types.Map:
					mark("map")
				case *types.Interface:
					if types.Identical(t, types.Universe.Lookup("error").Type()) {
						mark("error")
					} else {
						mark("interface")
					}
				case *types.Pointer:
					mark("pointer")
				case *types.Chan:
					mark("channel")
				case *types.Struct:
					mark("struct")
				case *types.Array:
					mark("array")
				case *types.Slice:
					mark("slice")
				}
			}
		}
		return true
	})
	sort.Strings(f.Calls)
}

// Inspect the entire record layout even when a method never reads a field.
// Pointer fields are a boundary and stop recursion into possibly cyclic types.
func recordShape(t types.Type, pkg *types.Package, role string, mark func(string)) {
	t = types.Unalias(t)
	if named, ok := t.(*types.Named); ok && named.Obj().Pkg() != nil && named.Obj().Pkg() != pkg {
		mark("foreign named type")
		return
	}
	suffix := " " + role
	switch u := t.Underlying().(type) {
	case *types.Struct:
		for i := 0; i < u.NumFields(); i++ {
			v := u.Field(i)
			if v.Embedded() {
				mark("embedded field")
			}
			recordShape(v.Type(), pkg, "field", mark)
		}
	case *types.Slice:
		if role != "parameter" || !types.Identical(u.Elem(), types.Typ[types.Byte]) {
			mark("slice" + suffix)
		}
	case *types.Pointer:
		mark("pointer" + suffix)
	case *types.Array:
		mark("array" + suffix)
	case *types.Basic:
		if u.Info()&(types.IsInteger|types.IsBoolean) == 0 {
			mark("noninteger scalar" + suffix)
		}
	case *types.Interface:
		mark("interface" + suffix)
	case *types.Map:
		mark("map" + suffix)
	case *types.Signature:
		mark("callback" + suffix)
	case *types.Chan:
		mark("channel" + suffix)
	}
}
