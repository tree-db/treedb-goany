// Package manifests names the immutable inputs to the testbed.
package manifests

import (
	"bufio"
	_ "embed"
	"fmt"
	"regexp"
	"strings"
)

//go:embed revisions.txt
var revisionFile string

const (
	CompilerRepo = "tree-db/goany"
	EngineRepo   = "tree-db/treedb"
)

var fullSHA = regexp.MustCompile("^[0-9a-f]{40}$")

type Revisions struct {
	Compiler string
	Engine   string
}

func Pinned() (Revisions, error) {
	return parse(revisionFile)
}

func parse(text string) (Revisions, error) {
	revisions := make(map[string]string)
	scanner := bufio.NewScanner(strings.NewReader(text))
	for scanner.Scan() {
		fields := strings.Fields(scanner.Text())
		if len(fields) != 2 {
			return Revisions{}, fmt.Errorf("expected repository and full revision in %q", scanner.Text())
		}
		name, sha := fields[0], fields[1]
		if name != CompilerRepo && name != EngineRepo {
			return Revisions{}, fmt.Errorf("unknown repository %q", name)
		}
		if !fullSHA.MatchString(sha) || sha == strings.Repeat("0", 40) {
			return Revisions{}, fmt.Errorf("%s: invalid full revision %q", name, sha)
		}
		if _, exists := revisions[name]; exists {
			return Revisions{}, fmt.Errorf("duplicate pin for %s", name)
		}
		revisions[name] = sha
	}
	if err := scanner.Err(); err != nil {
		return Revisions{}, err
	}
	if len(revisions) != 2 {
		return Revisions{}, fmt.Errorf("expected both compiler and engine pins")
	}
	return Revisions{Compiler: revisions[CompilerRepo], Engine: revisions[EngineRepo]}, nil
}
