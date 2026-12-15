package census

import (
	"go/ast"
	"go/token"
	"go/types"
)

const (
	fixedArray = "fixed-array"
	channel    = "channel"
	goroutine  = "goroutine"
	branch     = "branch"
	bodyless   = "bodyless"
)

func directReasons(dir string, d declaration) []Reason {
	reasons := []Reason{}
	add := func(class string, pos token.Pos, detail string) {
		reasons = append(reasons, Reason{Class: class, Location: locate(dir, d.pkg.Fset, pos), Detail: detail})
	}
	if d.decl.Body == nil {
		add(bodyless, d.decl.Name.Pos(), "declaration has no Go body")
	}
	// Inspect the whole declaration, including its signature and closures.
	ast.Inspect(d.decl, func(node ast.Node) bool {
		switch n := node.(type) {
		case *ast.ArrayType:
			if n.Len != nil {
				add(fixedArray, n.Pos(), "fixed-size array")
			}
		case *ast.ChanType:
			add(channel, n.Pos(), "channel type")
		case *ast.SendStmt:
			add(channel, n.Arrow, "channel send")
		case *ast.SelectStmt:
			add(channel, n.Select, "select statement")
		case *ast.UnaryExpr:
			if n.Op == token.ARROW {
				add(channel, n.OpPos, "channel receive")
			}
		case *ast.RangeStmt:
			typ := d.pkg.TypesInfo.TypeOf(n.X)
			if typ != nil {
				if _, ok := typ.Underlying().(*types.Chan); ok {
					add(channel, n.For, "range over channel")
				}
			}
		case *ast.GoStmt:
			add(goroutine, n.Go, "goroutine statement")
		case *ast.LabeledStmt:
			add(branch, n.Pos(), "labeled statement")
		case *ast.BranchStmt:
			if n.Label != nil {
				add(branch, n.Pos(), "labeled "+n.Tok.String())
			}
			if n.Tok == token.FALLTHROUGH {
				add(branch, n.Pos(), "switch fallthrough")
			}
		}
		return true
	})
	return reasons
}
