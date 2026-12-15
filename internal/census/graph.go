package census

import (
	"context"
	"fmt"
	"go/ast"
	"go/types"
	"path/filepath"
	"sort"
)

const (
	externalCall = "external-call"
	dynamicCall  = "dynamic-call"
)

func nativeBoundary(class string) bool {
	return class == bodyless || class == externalCall || class == dynamicCall
}

type incomingCall struct {
	caller int
	at     Location
}

// A route describes one shortest witness to a direct blocker. When reason is
// set, the witness ends at this declaration. Otherwise it follows next.
type route struct {
	known  bool
	next   int
	at     Location
	reason *Reason
}

type Analysis struct {
	report     Report
	classes    []string
	routes     map[string][]route
	ids        map[string]int
	boundaries [][]Reason
}

// Analyze adds a typed call graph to the direct syntax inventory. Each blocker
// class gets a reverse walk seeded by all declarations with that direct blocker.
func Analyze(ctx context.Context, dir, engine, compiler string) (*Analysis, error) {
	dir, err := filepath.Abs(dir)
	if err != nil {
		return nil, err
	}
	inv, err := load(ctx, dir, engine, compiler)
	if err != nil {
		return nil, err
	}
	a := &Analysis{
		report:     inv.report,
		routes:     make(map[string][]route),
		ids:        make(map[string]int, len(inv.declarations)),
		boundaries: make([][]Reason, len(inv.declarations)),
	}
	for index, function := range inv.report.Functions {
		a.ids[function.ID] = index
	}
	incoming := make([][]incomingCall, len(inv.declarations))
	for index, decl := range inv.declarations {
		if err := ctx.Err(); err != nil {
			return nil, err
		}
		seen := make(map[int]bool)
		ast.Inspect(decl.decl, func(node ast.Node) bool {
			expr := invocation(decl.pkg.TypesInfo, node)
			if expr == nil {
				return true
			}
			at := locate(dir, decl.pkg.Fset, expr.Pos())
			f, boundary := callTarget(decl.pkg.TypesInfo, expr)
			switch {
			case boundary != nil:
				boundary.Location = at
				a.boundaries[index] = append(a.boundaries[index], *boundary)
			case f != nil:
				id := functionID(f)
				callee, ok := a.ids[id]
				if !ok {
					a.boundaries[index] = append(a.boundaries[index], Reason{Class: externalCall, Location: at, Detail: id})
				} else if !seen[callee] {
					incoming[callee] = append(incoming[callee], incomingCall{caller: index, at: at})
					seen[callee] = true
				}
			}
			return true
		})
	}
	a.propagate(incoming)
	return a, nil
}

func invocation(info *types.Info, node ast.Node) ast.Expr {
	switch n := node.(type) {
	case *ast.CallExpr:
		if typ := info.Types[n.Fun]; !typ.IsType() {
			return n.Fun
		}
	case *ast.RangeStmt:
		// A range-over-function iterator is an implicit call.
		if typ := info.TypeOf(n.X); typ != nil {
			if _, ok := typ.Underlying().(*types.Signature); ok {
				return n.X
			}
		}
	}
	return nil
}

func callTarget(info *types.Info, expr ast.Expr) (*types.Func, *Reason) {
	expr = ast.Unparen(expr)
	switch n := expr.(type) {
	case *ast.IndexExpr:
		if instantiated(info, n.X) {
			expr = ast.Unparen(n.X)
		}
	case *ast.IndexListExpr:
		if instantiated(info, n.X) {
			expr = ast.Unparen(n.X)
		}
	}
	var called types.Object
	switch n := expr.(type) {
	case *ast.Ident:
		called = info.Uses[n]
	case *ast.SelectorExpr:
		if selection := info.Selections[n]; selection != nil && types.IsInterface(selection.Recv()) {
			return nil, dynamicBoundary(expr)
		}
		called = info.Uses[n.Sel]
	case *ast.FuncLit:
		// Its body is already visited as part of the enclosing declaration.
		return nil, nil
	}
	switch f := called.(type) {
	case *types.Func:
		// A concrete receiver may promote a method from an embedded interface.
		if recv := f.Signature().Recv(); recv != nil && types.IsInterface(recv.Type()) {
			return nil, dynamicBoundary(expr)
		}
		if f.Pkg() != nil {
			return f, nil
		}
	case *types.Builtin:
		if f.Pkg() == types.Unsafe {
			return nil, &Reason{Class: externalCall, Detail: "unsafe." + f.Name()}
		}
		return nil, nil
	}
	return nil, dynamicBoundary(expr)
}

func instantiated(info *types.Info, expr ast.Expr) bool {
	var name *ast.Ident
	switch n := ast.Unparen(expr).(type) {
	case *ast.Ident:
		name = n
	case *ast.SelectorExpr:
		name = n.Sel
	}
	_, ok := info.Instances[name]
	return ok
}

func dynamicBoundary(expr ast.Expr) *Reason {
	return &Reason{Class: dynamicCall, Detail: "unresolved callee " + types.ExprString(expr)}
}

func (a *Analysis) propagate(incoming [][]incomingCall) {
	seeds := make(map[string][]int)
	for index, f := range a.report.Functions {
		for _, reasons := range [][]Reason{f.DirectReasons, a.boundaries[index]} {
			for i := range reasons {
				reason := &reasons[i]
				routes := a.routes[reason.Class]
				if routes == nil {
					routes = make([]route, len(incoming))
					a.routes[reason.Class] = routes
					a.classes = append(a.classes, reason.Class)
				}
				if !routes[index].known {
					routes[index] = route{known: true, reason: reason}
					seeds[reason.Class] = append(seeds[reason.Class], index)
				}
			}
		}
	}
	sort.Strings(a.classes)
	for _, class := range a.classes {
		routes := a.routes[class]
		queue := seeds[class]
		for head := 0; head < len(queue); head++ {
			callee := queue[head]
			for _, edge := range incoming[callee] {
				if routes[edge.caller].known {
					continue
				}
				routes[edge.caller] = route{known: true, next: callee, at: edge.at}
				queue = append(queue, edge.caller)
			}
		}
	}
}

type Step struct {
	Function string    `json:"function"`
	Call     *Location `json:"call,omitempty"`
}

type Witness struct {
	Class  string `json:"class"`
	Path   []Step `json:"path"`
	Reason Reason `json:"reason"`
}

type Explanation struct {
	SchemaVersion     int       `json:"schema_version"`
	EngineRevision    string    `json:"engine_revision"`
	CompilerRevision  string    `json:"compiler_revision"`
	Function          Function  `json:"function"`
	CallGraphEligible bool      `json:"call_graph_eligible"`
	Witnesses         []Witness `json:"witnesses"`
}

// Explain returns one shortest call-site witness per reachable blocker class.
func (a *Analysis) Explain(id string) (Explanation, error) {
	start, ok := a.ids[id]
	if !ok {
		return Explanation{}, fmt.Errorf("unknown function ID %q; use census output for exact IDs", id)
	}
	explanation := Explanation{
		SchemaVersion:    SchemaVersion,
		EngineRevision:   a.report.EngineRevision,
		CompilerRevision: a.report.CompilerRevision,
		Function:         a.report.Functions[start],
		Witnesses:        []Witness{},
	}
	for _, class := range a.classes {
		routes := a.routes[class]
		if !routes[start].known {
			continue
		}
		witness := Witness{Class: class}
		for index := start; ; {
			r := routes[index]
			step := Step{Function: a.report.Functions[index].ID}
			if r.reason != nil {
				witness.Path = append(witness.Path, step)
				witness.Reason = *r.reason
				break
			}
			step.Call = &r.at
			witness.Path = append(witness.Path, step)
			index = r.next
		}
		explanation.Witnesses = append(explanation.Witnesses, witness)
	}
	explanation.CallGraphEligible = len(explanation.Witnesses) == 0
	return explanation, nil
}
