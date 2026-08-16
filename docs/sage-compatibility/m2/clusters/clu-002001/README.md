# clu-002001 information-set decoder feasibility

This is a fail-closed bounded-feasibility result for all 15 frozen public
symbols in `sage.coding.information_set_decoder`. The pinned Sage 10.9 source
is ordinary Python and Lee-Brickell itself requires no external CAS provider,
but the selected module is not a leaf: Sage.js currently lacks the linear-code
parent, decoder protocol, ambient-code membership contract, registration, and
an owned `sage.coding` package boundary.

The committed oracle records exact constructor, method, error, and seeded
decoding behavior. Independent checks establish code membership, Hamming
distance, and generator/message agreement. The compute-vm benchmark records
seven seeded repetitions at binary `[16,8]`, `[32,16]`, and `[64,32]` sizes.
The focused provider trace distinguishes broad `sage.all` initialization from
the selected workload: no provider child process was observed. It explicitly
does not instrument in-process calls and therefore makes no provider-independence claim.

Implementation is deliberately deferred as four finite packages in
`assessment.json`. Integration must first own and implement the linear-code
foundation. A partial standalone Lee-Brickell class would expose objects that
cannot satisfy the selected Sage code/decoder contracts and is rejected.

Run `python3 test_feasibility.py` to verify frozen scope, artifacts, invariants,
provider qualification, benchmark bounds, schema validity, and the exact
partition of all selected operations.
