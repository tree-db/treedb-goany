package census

import (
	"os"
	"testing"
)

// BenchmarkPinned measures a staged archive. Downloads, staging and JSON output
// stay outside the measurement. B/op accounts for the Go process only.
func BenchmarkPinned(b *testing.B) {
	dir := os.Getenv("CENSUS_ARCHIVE")
	if dir == "" {
		b.Skip("set CENSUS_ARCHIVE to the pinned TreeDB archive")
	}
	const functions = 36041
	b.Run("Scan", func(b *testing.B) {
		b.ReportAllocs()
		for b.Loop() {
			r, err := Scan(b.Context(), dir, "engine", "compiler")
			if err != nil || r.Denominator != functions || r.DirectEligible != 33856 {
				b.Fatalf("unexpected inventory %d/%d, err %v", r.DirectEligible, r.Denominator, err)
			}
		}
	})
	b.Run("Analyze", func(b *testing.B) {
		b.ReportAllocs()
		for b.Loop() {
			a, err := Analyze(b.Context(), dir, "engine", "compiler")
			if err != nil || a.report.Denominator != functions {
				b.Fatalf("invalid dependency inventory, err %v", err)
			}
		}
	})
	b.Run("Score", func(b *testing.B) {
		a, err := Analyze(b.Context(), dir, "engine", "compiler")
		if err != nil {
			b.Fatal(err)
		}
		b.ReportAllocs()
		for b.Loop() {
			s := a.Scorecard()
			if s.Denominator != functions || s.CallGraphEligible != 7299 || s.NativeBoundaries != 28548 {
				b.Fatal("unexpected pinned scorecard")
			}
		}
	})
}
