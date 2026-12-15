package census

import (
	"context"
	"encoding/json"
	"slices"
	"testing"
)

func TestDependencyWitnessesAndMarginalUplift(t *testing.T) {
	dir := writeFixture(t, map[string]string{
		"fixture.go": `package fixture
import (
    "example.org/fixture/helper"
    "fmt"
    "unsafe"
)
type Bad struct{}
func (Bad) Hit() { var _ [2]byte }
type Good struct{}
func (Good) Hit() {}
func Safe() { Good{}.Hit() }
func CycleA() { CycleB() }
func CycleB() { CycleA(); Bad{}.Hit() }
func CleanA() { CleanB() }
func CleanB() { CleanA() }
func ViaExpression() { Bad.Hit(Bad{}) }
func ViaHelper() { helper.Hit() }
func ViaClosure() { (func() { helper.Hit() })() }
func ViaGeneric() { helper.Generic[int]() }
type Box[T any] struct {}
func (Box[T]) Blocked() { helper.Hit() }
func ViaGenericMethod() { Box[int]{}.Blocked() }
func Native() { fmt.Sprint(1); _ = unsafe.Sizeof(10) }
func Both() { CycleA(); Native() }
type Hitter interface{ Hit() }
func Interface(i Hitter) { i.Hit() }
type Embedded struct{ Hitter }
func Promoted(e Embedded) { e.Hit() }
func Value(f func()) { (f)() }
func Indexed(fs []func()) { fs[0]() }
func Constrained[T Hitter](v T) { v.Hit() }
func Iterator(f func(func(int) bool)) { for range f {} }
`,
		"helper/fixture.go": `package helper
func Hit() { var _ [2]byte }
func Generic[T any]() { Hit() }
`,
	})
	a, err := Analyze(context.Background(), dir, "engine", "compiler")
	if err != nil {
		t.Fatal(err)
	}
	prefix := "example.org/fixture."
	explain := func(name string) Explanation {
		t.Helper()
		result, err := a.Explain(prefix + name)
		if err != nil {
			t.Fatal(err)
		}
		return result
	}
	for _, name := range []string{"Safe", "CleanA", "CleanB"} {
		if got := explain(name); !got.CallGraphEligible || len(got.Witnesses) != 0 {
			t.Errorf("%s should be independent: %#v", name, got)
		}
	}
	for _, name := range []string{"Interface", "Promoted", "Value", "Indexed", "Constrained", "Iterator"} {
		got := explain(name)
		if !got.Function.DirectEligible || got.CallGraphEligible || len(got.Witnesses) != 1 || got.Witnesses[0].Class != dynamicCall {
			t.Errorf("%s should have one unresolved dynamic boundary: %#v", name, got)
		}
	}
	for name, want := range map[string][]string{
		"CycleA":           {prefix + "CycleA", prefix + "CycleB", prefix + "Bad.Hit"},
		"ViaExpression":    {prefix + "ViaExpression", prefix + "Bad.Hit"},
		"ViaHelper":        {prefix + "ViaHelper", "example.org/fixture/helper.Hit"},
		"ViaClosure":       {prefix + "ViaClosure", "example.org/fixture/helper.Hit"},
		"ViaGeneric":       {prefix + "ViaGeneric", "example.org/fixture/helper.Generic", "example.org/fixture/helper.Hit"},
		"ViaGenericMethod": {prefix + "ViaGenericMethod", prefix + "Box.Blocked", "example.org/fixture/helper.Hit"},
	} {
		got := explain(name)
		if !got.Function.DirectEligible || got.CallGraphEligible || len(got.Witnesses) != 1 {
			t.Fatalf("%s should inherit one blocker: %#v", name, got)
		}
		witness := got.Witnesses[0]
		var path []string
		for i, step := range witness.Path {
			path = append(path, step.Function)
			if i < len(witness.Path)-1 && (step.Call == nil || step.Call.Line == 0) {
				t.Errorf("%s has no physical call site at %s", name, step.Function)
			}
		}
		if witness.Class != fixedArray || !slices.Equal(path, want) || witness.Reason.Location.Line == 0 {
			t.Errorf("%s: got %#v, want fixed-array path %v", name, witness, want)
		}
	}
	both := explain("Both")
	if both.CallGraphEligible || len(both.Witnesses) != 2 {
		t.Fatalf("Both should have two blocker classes: %#v", both)
	}
	score := a.Scorecard()
	if score.Denominator != 23 || score.DirectEligible != 21 || score.CallGraphEligible != 4 || score.NativeBoundaries != 8 {
		t.Fatalf("unexpected score totals: %#v", score)
	}
	wantClasses := []ClassScore{
		{Class: fixedArray, DirectFunctions: 2, AffectedFunctions: 12, SoleClassUnlocks: 11, RemainingBlockedIfRemoved: 8, RemainingNativeIfRemoved: 8},
		{Class: dynamicCall, DirectFunctions: 6, AffectedFunctions: 6, SoleClassUnlocks: 6, RemainingBlockedIfRemoved: 13, RemainingNativeIfRemoved: 2, NativeBoundary: true},
		{Class: externalCall, DirectFunctions: 1, AffectedFunctions: 2, SoleClassUnlocks: 1, RemainingBlockedIfRemoved: 18, RemainingNativeIfRemoved: 6, NativeBoundary: true},
	}
	if !slices.Equal(score.Classes, wantClasses) {
		t.Errorf("wrong class scores: got %#v, want %#v", score.Classes, wantClasses)
	}
	if want := []ExternalTarget{{Symbol: "fmt.Sprint", CallSites: 1}, {Symbol: "unsafe.Sizeof", CallSites: 1}}; !slices.Equal(score.ExternalTargets, want) {
		t.Errorf("wrong external boundaries: got %#v, want %#v", score.ExternalTargets, want)
	}
	if _, err := a.Explain(prefix + "missing"); err == nil {
		t.Error("explain accepted an unknown declaration")
	}

	again, err := Analyze(context.Background(), dir, "engine", "compiler")
	if err != nil {
		t.Fatal(err)
	}
	firstJSON, err := json.Marshal(score)
	if err != nil {
		t.Fatal(err)
	}
	secondJSON, err := json.Marshal(again.Scorecard())
	if err != nil {
		t.Fatal(err)
	}
	if string(firstJSON) != string(secondJSON) {
		t.Fatal("repeated scorecard did not serialize identically")
	}
}

func TestGenericRangeOperations(t *testing.T) {
	dir := writeFixture(t, map[string]string{"fixture.go": `package fixture
type Channel interface { ~chan int | ~<-chan int }
func Drain[C Channel](ch C) { for range ch {} }
type Input chan int; func Caller(c Input) { Drain(c) }
func Iterate[F ~func(func(int) bool)](f F) { for range f {} }
func Run(f func(func(int) bool)) { Iterate(f) }
type SliceConstraint interface{~[]int | ~chan int; ~[]int}; func Slice[S SliceConstraint](s S) { for range s {} }
`})
	a, err := Analyze(context.Background(), dir, "engine", "compiler")
	if err != nil {
		t.Fatal(err)
	}
	for name, class := range map[string]string{"Drain": channel, "Caller": channel, "Iterate": dynamicCall, "Run": dynamicCall, "Slice": ""} {
		got, err := a.Explain("example.org/fixture." + name)
		if err != nil {
			t.Fatal(err)
		}
		if got.CallGraphEligible != (class == "") || (class != "" && (len(got.Witnesses) != 1 || got.Witnesses[0].Class != class)) {
			t.Errorf("%s: %#v", name, got)
		}
	}
}
