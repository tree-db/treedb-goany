package census

import (
	"go/types"

	"golang.org/x/exp/typeparams"
)

// A valid generic range has compatible operands throughout its type set.
// Normalize intersections and unions before looking for an implicit operation.
func rangeOperand(t types.Type) types.Type {
	if t == nil {
		return nil
	}
	if _, ok := types.Unalias(t).(*types.TypeParam); ok {
		terms, err := typeparams.NormalTerms(t)
		if err != nil || len(terms) == 0 {
			return nil
		}
		t = terms[0].Type()
	}
	return t.Underlying()
}
