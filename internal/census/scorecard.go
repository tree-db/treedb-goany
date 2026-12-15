package census

import "sort"

type ClassScore struct {
	Class                     string `json:"class"`
	DirectFunctions           int    `json:"direct_functions"`
	AffectedFunctions         int    `json:"affected_functions"`
	SoleClassUnlocks          int    `json:"sole_class_unlocks"`
	RemainingBlockedIfRemoved int    `json:"remaining_blocked_if_removed"`
	RemainingNativeIfRemoved  int    `json:"remaining_native_boundary_functions_if_removed"`
	NativeBoundary            bool   `json:"native_boundary"`
}

type ExternalTarget struct {
	Symbol    string `json:"symbol"`
	CallSites int    `json:"call_sites"`
}

type Scorecard struct {
	SchemaVersion     int              `json:"schema_version"`
	Analysis          string           `json:"analysis"`
	EngineRevision    string           `json:"engine_revision"`
	CompilerRevision  string           `json:"compiler_revision"`
	Build             Build            `json:"build"`
	Denominator       int              `json:"declared_functions"`
	DirectEligible    int              `json:"direct_eligible_functions"`
	CallGraphEligible int              `json:"call_graph_eligible_functions"`
	NativeBoundaries  int              `json:"native_boundary_functions"`
	ExternalTargets   []ExternalTarget `json:"external_targets"`
	Classes           []ClassScore     `json:"classes"`
	Limitations       []string         `json:"limitations"`
}

// Scorecard ranks hypothetical removal of one blocker class at a time.
func (a *Analysis) Scorecard() Scorecard {
	report := a.report
	score := Scorecard{
		SchemaVersion:    SchemaVersion,
		Analysis:         "static-typed-call-graph-estimate",
		EngineRevision:   report.EngineRevision,
		CompilerRevision: report.CompilerRevision,
		Build:            report.Build,
		Denominator:      report.Denominator,
		DirectEligible:   report.DirectEligible,
		Classes:          make([]ClassScore, len(a.classes)),
		ExternalTargets:  []ExternalTarget{},
		Limitations: []string{
			"Counts describe declared functions and methods in the selected build, with no backend execution.",
			"Only resolved calls within the selected module are followed. Calls outside it and unresolved dispatch are boundaries.",
			"Closures are attributed to their enclosing declaration. All syntactic call sites are considered, including dead branches.",
			"Type-only dependencies, package initialization, state and effects, address-taken functions, and backend-specific restrictions are outside this call analysis.",
			"Removing a class is hypothetical and leaves all other modeled classes in place.",
		},
	}
	for i, class := range a.classes {
		score.Classes[i] = ClassScore{Class: class, NativeBoundary: nativeBoundary(class)}
	}
	onlyNative := make([]int, len(a.classes))
	targets := make(map[string]int)
	for pos := range report.Functions {
		blockers, native := 0, 0
		lastBlocker, lastNative := -1, -1
		for i, class := range a.classes {
			r := a.routes[class][pos]
			if !r.known {
				continue
			}
			score.Classes[i].AffectedFunctions++
			if r.reason != nil {
				score.Classes[i].DirectFunctions++
			}
			blockers++
			lastBlocker = i
			if score.Classes[i].NativeBoundary {
				native++
				lastNative = i
			}
		}
		if blockers == 0 {
			score.CallGraphEligible++
		} else if blockers == 1 {
			score.Classes[lastBlocker].SoleClassUnlocks++
		}
		if native > 0 {
			score.NativeBoundaries++
		}
		if native == 1 {
			onlyNative[lastNative]++
		}
		for _, reason := range a.boundaries[pos] {
			if reason.Class == externalCall {
				targets[reason.Detail]++
			}
		}
	}
	for i := range score.Classes {
		class := &score.Classes[i]
		class.RemainingBlockedIfRemoved = score.Denominator - score.CallGraphEligible - class.SoleClassUnlocks
		class.RemainingNativeIfRemoved = score.NativeBoundaries - onlyNative[i]
	}
	sort.Slice(score.Classes, func(i, j int) bool {
		left, right := score.Classes[i], score.Classes[j]
		if left.SoleClassUnlocks != right.SoleClassUnlocks {
			return left.SoleClassUnlocks > right.SoleClassUnlocks
		}
		return left.Class < right.Class
	})
	for target, count := range targets {
		score.ExternalTargets = append(score.ExternalTargets, ExternalTarget{Symbol: target, CallSites: count})
	}
	sort.Slice(score.ExternalTargets, func(i, j int) bool { return score.ExternalTargets[i].Symbol < score.ExternalTargets[j].Symbol })
	return score
}
