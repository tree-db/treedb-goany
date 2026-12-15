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
	const usage = "usage: treedb-goany census|scorecard|explain -repo TREE_DB_CHECKOUT [-function ID for explain]"
	if len(args) == 0 {
		return fmt.Errorf("%s", usage)
	}
	command := args[0]
	switch command {
	case "census", "scorecard", "explain":
	default:
		return fmt.Errorf("%s", usage)
	}
	flags := flag.NewFlagSet(args[0], flag.ContinueOnError)
	flags.SetOutput(stderr)
	repo := flags.String("repo", "", "clean TreeDB Git checkout containing the pinned revision")
	function := ""
	if command == "explain" {
		flags.StringVar(&function, "function", "", "exact ID from census output")
	}
	if err := flags.Parse(args[1:]); err != nil {
		return err
	}
	if *repo == "" || flags.NArg() != 0 || (command == "explain" && function == "") {
		return fmt.Errorf("%s", usage)
	}
	pins, err := manifests.Pinned()
	if err != nil {
		return err
	}
	var report any
	err = source.WithSnapshot(ctx, *repo, pins.Engine, func(dir string) error {
		if command == "census" {
			result, err := census.Scan(ctx, dir, pins.Engine, pins.Compiler)
			report = result
			return err
		}
		analysis, err := census.Analyze(ctx, dir, pins.Engine, pins.Compiler)
		if err != nil {
			return err
		}
		if command == "scorecard" {
			report = analysis.Scorecard()
			return nil
		}
		report, err = analysis.Explain(function)
		return err
	})
	if err != nil {
		return err
	}
	enc := json.NewEncoder(stdout)
	enc.SetIndent("", "  ")
	return enc.Encode(report)
}
