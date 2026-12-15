package main

import (
	"context"
	"encoding/json"
	"flag"
	"fmt"
	"io"
	"os"
	"os/signal"

	"github.com/tree-db/treedb-goany/internal/census"
	"github.com/tree-db/treedb-goany/internal/source"
	"github.com/tree-db/treedb-goany/manifests"
)

func main() {
	ctx, cancel := signal.NotifyContext(context.Background(), os.Interrupt)
	defer cancel()
	if err := run(ctx, os.Args[1:], os.Stdout, os.Stderr); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}

func run(ctx context.Context, args []string, stdout, stderr io.Writer) error {
	if len(args) == 0 || args[0] != "census" {
		return fmt.Errorf("usage: treedb-goany census -repo TREE_DB_CHECKOUT")
	}
	flags := flag.NewFlagSet(args[0], flag.ContinueOnError)
	flags.SetOutput(stderr)
	repo := flags.String("repo", "", "clean TreeDB Git checkout containing the pinned revision")
	if err := flags.Parse(args[1:]); err != nil {
		return err
	}
	if *repo == "" || flags.NArg() != 0 {
		return fmt.Errorf("usage: treedb-goany census -repo TREE_DB_CHECKOUT")
	}
	pins, err := manifests.Pinned()
	if err != nil {
		return err
	}
	var report census.Report
	err = source.WithSnapshot(ctx, *repo, pins.Engine, func(dir string) error {
		var err error
		report, err = census.Scan(ctx, dir, pins.Engine, pins.Compiler)
		return err
	})
	if err != nil {
		return err
	}
	enc := json.NewEncoder(stdout)
	enc.SetIndent("", "  ")
	return enc.Encode(report)
}
