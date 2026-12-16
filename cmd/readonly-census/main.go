// Command readonly-census inventories a staged production Go import graph.
package main

import (
	"context"
	"encoding/json"
	"fmt"
	"os"

	"github.com/tree-db/treedb-goany/internal/census"
)

func main() {
	if len(os.Args) != 2 {
		fmt.Fprintln(os.Stderr, "usage: readonly-census ARCHIVED_MODULE")
		os.Exit(2)
	}
	graph, err := census.Readonly(context.Background(), os.Args[1])
	if err == nil {
		err = json.NewEncoder(os.Stdout).Encode(graph)
	}
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
