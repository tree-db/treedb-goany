// Package reference provides a small native Go fixture for testbed bring-up.
package reference

// WeightedByteSum combines an accumulator, a narrowing conversion and a bit
// mask using Go arithmetic. Fixture callers can compare a generated function
// against this deterministic native result.
func WeightedByteSum(values []byte) uint32 {
	var sum uint32
	for index, value := range values {
		sum += uint32(uint8(index)+1) * uint32(value&0x7f)
	}
	return sum
}
