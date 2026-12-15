package reference

import "testing"

func TestWeightedByteSum(t *testing.T) {
	if got := WeightedByteSum([]byte{0xff, 0x80, 0x05}); got != 142 {
		t.Fatalf("got %d, want 142", got)
	}
	if got := WeightedByteSum(nil); got != 0 {
		t.Fatalf("empty input: got %d, want 0", got)
	}
}
