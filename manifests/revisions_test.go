package manifests

import (
	"strings"
	"testing"
)

func TestInvalidPins(t *testing.T) {
	compiler := CompilerRepo + " " + strings.Repeat("a", 40) + "\n"
	for _, text := range []string{
		compiler,
		compiler + CompilerRepo + " " + strings.Repeat("b", 40) + "\n",
		compiler + EngineRepo + " main\n",
		compiler + EngineRepo + " b2d1550\n",
		compiler + EngineRepo + " " + strings.Repeat("0", 40) + "\n",
		compiler + EngineRepo + " " + strings.Repeat("A", 40) + "\n",
		compiler + EngineRepo + " " + strings.Repeat("b", 40) + " extra\n",
		compiler + "other/engine " + strings.Repeat("b", 40) + "\n",
	} {
		if _, err := parse(text); err == nil {
			t.Errorf("accepted invalid manifest %q", text)
		}
	}
	if _, err := Pinned(); err != nil {
		t.Fatalf("embedded inputs: %v", err)
	}
}
