# Readonly · Rust library coverage

TreeDB b31ad87feee15486df440552b6cf60a43eb956c3 · Goany d362c4e6f88e6096c1160558490db24fbf88c7bd

go version go1.26.3 linux/amd64 · rustc 1.92.0 (ded5c06cf 2025-12-08)

| Origin | Packages | Analyzed declarations |
|---|---:|---:|
| engine | 17 | 1157 |
| external | 36 | 3230 |
| stdlib | 114 | 7523 |

| Scope | Analyzed | Probed | Emitted | Compiled | Differential |
|---|---:|---:|---:|---:|---:|
| TreeDB | 1157 | 552 | 33 | 33 | 27 |
| Reachable TreeDB | 343 | 107 | 15 | 15 | 14 |
| Readonly API | 7 | 7 | 0 | 0 | 0 |

Only selectable TreeDB exports were probed individually. Unprobed helpers and dependencies have unknown outcomes. Reachability follows static calls within TreeDB from the public readonly roots.

## Modeled impact

Sole counts are potential gains if the sole modeled blocker disappeared. Chains include overlapping blockers. First counts are observed record-mode diagnostics, including errors in dependencies.

| Gap | First | Direct | Chains | Sole | Sole exports | Sole reachable | API |
|---|---:|---:|---:|---:|---:|---:|---:|
| slice forwarding | 3 | 277 | 461 | 6 | 0 | 3 | 6 |
| loops | 2 | 238 | 598 | 3 | 0 | 3 | 6 |
| foreign named types | 97 | 624 | 726 | 4 | 0 | 2 | 6 |
| slice fields | 0 | 462 | 735 | 2 | 1 | 2 | 6 |
| switch | 0 | 43 | 243 | 4 | 0 | 1 | 6 |
| division | 1 | 103 | 443 | 3 | 1 | 1 | 6 |
| pointer parameters | 0 | 318 | 561 | 1 | 0 | 1 | 6 |
| error representation | 80 | 193 | 453 | 1 | 0 | 1 | 6 |
| builtin cap | 0 | 69 | 333 | 1 | 0 | 1 | 5 |
| mutable receivers | 1 | 1 | 30 | 1 | 1 | 1 | 3 |
| general tuples | 6 | 225 | 491 | 1 | 0 | 0 | 6 |
| pointer fields | 0 | 608 | 679 | 1 | 1 | 0 | 6 |
| parallel assignment | 0 | 365 | 586 | 0 | 0 | 0 | 7 |
| if initializers | 0 | 188 | 468 | 0 | 0 | 0 | 6 |
| else branches | 0 | 181 | 519 | 0 | 0 | 0 | 6 |
| interface fields | 0 | 507 | 577 | 0 | 0 | 0 | 6 |
| cross-package calls | 5 | 196 | 502 | 0 | 0 | 0 | 7 |
| named results | 0 | 71 | 292 | 0 | 0 | 0 | 5 |
| slice results | 0 | 149 | 393 | 0 | 0 | 0 | 5 |
| builtin make | 0 | 87 | 373 | 0 | 0 | 0 | 6 |
| noninteger scalar fields | 0 | 109 | 307 | 0 | 0 | 0 | 6 |
| channel fields | 0 | 97 | 296 | 0 | 0 | 0 | 6 |
| array fields | 0 | 251 | 382 | 0 | 0 | 0 | 5 |
| builtin copy | 0 | 78 | 340 | 0 | 0 | 0 | 5 |
| defer | 0 | 117 | 325 | 0 | 0 | 0 | 6 |
| pointer results | 0 | 104 | 382 | 0 | 0 | 0 | 5 |
| map fields | 0 | 22 | 117 | 0 | 0 | 0 | 6 |
| interface parameters | 0 | 80 | 242 | 0 | 0 | 0 | 6 |
| builtin delete | 0 | 6 | 104 | 0 | 0 | 0 | 6 |
| type assertions | 0 | 23 | 273 | 0 | 0 | 0 | 5 |
| callback fields | 0 | 168 | 202 | 0 | 0 | 0 | 4 |
| builtin append | 0 | 71 | 194 | 0 | 0 | 0 | 6 |
| generics | 85 | 164 | 300 | 0 | 0 | 0 | 5 |
| closures | 0 | 38 | 168 | 0 | 0 | 0 | 6 |
| slice parameters | 0 | 56 | 198 | 0 | 0 | 0 | 5 |
| callback parameters | 0 | 84 | 168 | 0 | 0 | 0 | 5 |
| builtin clear | 1 | 14 | 76 | 0 | 0 | 0 | 3 |
| noninteger scalar parameters | 0 | 47 | 126 | 0 | 0 | 0 | 2 |
| builtin Sizeof | 0 | 111 | 269 | 0 | 0 | 0 | 2 |
| builtin new | 0 | 7 | 112 | 0 | 0 | 0 | 3 |
| builtin SliceData | 0 | 3 | 62 | 0 | 0 | 0 | 2 |
| builtin Add | 0 | 2 | 60 | 0 | 0 | 0 | 2 |
| builtin close | 0 | 4 | 42 | 0 | 0 | 0 | 2 |
| array results | 0 | 8 | 21 | 0 | 0 | 0 | 1 |
| builtin Slice | 0 | 2 | 57 | 0 | 0 | 0 | 1 |
| interface results | 0 | 34 | 108 | 0 | 0 | 0 | 1 |
| noninteger scalar results | 0 | 6 | 7 | 0 | 0 | 0 | 1 |
| array parameters | 0 | 8 | 14 | 0 | 0 | 0 | 0 |
| array representation | 6 | 0 | 0 | 0 | 0 | 0 | 0 |
| builtin String | 0 | 1 | 11 | 0 | 0 | 0 | 0 |
| builtin max | 0 | 4 | 61 | 0 | 0 | 0 | 0 |
| builtin min | 0 | 11 | 67 | 0 | 0 | 0 | 0 |
| callback representation | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| callback results | 0 | 1 | 1 | 0 | 0 | 0 | 0 |
| goroutines | 0 | 2 | 27 | 0 | 0 | 0 | 0 |
| noninteger scalar representation | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| pointer representation | 98 | 0 | 0 | 0 | 0 | 0 | 0 |
| slice representation | 119 | 0 | 0 | 0 | 0 | 0 | 0 |
| unclassified | 4 | 0 | 0 | 0 | 0 | 0 | 0 |
| variadic | 2 | 4 | 30 | 0 | 0 | 0 | 0 |
| boundary: dependency call | 5 | 420 | 729 | 19 | 4 | 7 | 7 |
| boundary: dynamic dispatch | 0 | 121 | 432 | 0 | 0 | 0 | 6 |
| boundary: no body | 2 | 9 | 103 | 0 | 0 | 0 | 5 |
| boundary: unsafe | 0 | 127 | 337 | 0 | 0 | 0 | 4 |
| boundary: unclassified diagnostic | 0 | 4 | 199 | 0 | 0 | 0 | 2 |
