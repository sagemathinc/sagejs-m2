# Sage compatibility M1/M2 archive

This repository preserves the experimental Sage compatibility census and
calibrated M2 pilot that were developed in `sagemathinc/sagejs` during August
2026. The experiment was useful, but exhaustive Sage API compatibility is not
the product direction for Sage.js. Its history is kept here so the evidence,
implementation candidates, and methodological results remain inspectable
without making ordinary Sage.js clones download the generated census.

- Source repository: `https://github.com/sagemathinc/sagejs`
- First generated-census commit: `f45e65d5370a0503fb6104804c78541e87a5a5f2`
- Closed M2 pilot commit: `0c0dbfe11605dd32498fdc7dfa8b789264aa5d5e`
- Preserved source branches: 54
- Archive date: 2026-08-18
- GitHub Actions: intentionally disabled

The archive's `main` branch adds only this manifest on top of the closed M2
pilot. The original pilot tip is also preserved unchanged as
`agent/sage-compatibility-m2-pilot`. Every branch below retains its original
name and exact source-repository tip.

| Branch | Archived tip |
| --- | --- |
| `agent/conway-polynomials-feasibility` | `8dfde8fa216b761141bbee3d3c3dbbff909bdbf2` |
| `agent/elliptic-curves-mixed-feasibility` | `43b2c613669b3f318fd766f3c3ad030f37a65968` |
| `agent/information-set-decoder-feasibility` | `8ea845d4f7aa937468b82d93ebda6721410473f3` |
| `agent/interface-feature-m2` | `1394ac79eaf9dfd2af31cd3bf3fc7a7b64fd3558` |
| `agent/linear-codes-examples-feasibility` | `c59b741643570912f0f61dac33660589d0af67be` |
| `agent/m2-arrow-closure-000876` | `4df476a9967d4bc55d51092cc5d7956d3762c5ae` |
| `agent/m2-benchmark-capability-000756` | `bd0e08af16e2e002e801ce3b32be56f9d61b6485` |
| `agent/m2-clu-000050` | `f470e7a67f7f91672417970eac5e2fcaf20f32a5` |
| `agent/m2-clu-001714` | `1fb282376b44c1364143f6b26ad50f7cd103e0e7` |
| `agent/m2-clu-002493` | `a33915f919abc464d2d051ef2f623eaeaf28327f` |
| `agent/m2-clu-002494` | `2136b3b883a2ab5eb7ff6399a146c6932ec970bf` |
| `agent/m2-clu-004983` | `f7b200c1f194b54083e0afe57c2d2ce397af71a0` |
| `agent/m2-coalgebras-001160` | `8bdda1ef6dee0f58a2f34cc0b4167d68f216aae0` |
| `agent/m2-complex-interval` | `834e27938c5cc2c789e2788c218d5af508fcca2d` |
| `agent/m2-cremona-database-000577` | `d57b321cb95f185a5185a6ba1721991518e6332f` |
| `agent/m2-doctest-forker-004815` | `748536de3572e8aaf8daba66f25e1ca0470a4e8e` |
| `agent/m2-expression-part1` | `d61b5f8b900d804d71565a474287b7b01bc8e5d0` |
| `agent/m2-feasibility-clu-005609` | `7f0b850e67bd787ad5e25b2664b1c2c4d39965ac` |
| `agent/m2-feasibility-symbolics-000075` | `aeaa3b96f00e25f713b9a4bc94d3da79d65510d5` |
| `agent/m2-gaussian-mixture` | `263f9fe1f0d90fb997a0194453b65b7c0d9b9cca` |
| `agent/m2-graded-resolution` | `22e27b8f8ed16e209c0874c78047df61d5c65543` |
| `agent/m2-graph-generators-005817` | `b3ba726c21aaaf04396f562e9235a3bee27102f6` |
| `agent/m2-ideal-protocol-002048` | `6c54b07f0df69c588ed571c3e0cd666e60e66fd3` |
| `agent/m2-indexed-free-groups` | `d92789cd7ab09782d6a5a39c5366a4fceff6d8f3` |
| `agent/m2-lazy-species-004988` | `45e5536d0154113d721a22010dbd4a7bfd6637d0` |
| `agent/m2-lazy-species-minimal` | `5bde34aa9c4a69abdd8cfc7d3b1d916e0a88f9fb` |
| `agent/m2-linear-code-part2-000906` | `ca0708c2f651902f840b79a123f3e1026311eae0` |
| `agent/m2-manifold-feasibility` | `84df1c47988191ba1ec08480817604644e764aee` |
| `agent/m2-matrix-polynomial-dense-000777` | `d19c3c67dcb72938b1d7f4519833cb77e23b0887` |
| `agent/m2-mpolydict-coefficient-005850` | `2292b3dc2b3508bae075caf5c1353fc3dbcb61fc` |
| `agent/m2-number-field-embeddings-002719` | `85d1d890d0a5d2967848bd1c5063dd12091be3dd` |
| `agent/m2-pari-quadratic-form-feasibility` | `4d11c6d29f9747aa9570726adf41cf10f3038be2` |
| `agent/m2-power-series-poly` | `e8e5fc207315ee3109ddfe06f1388b0938221c66` |
| `agent/m2-pq-platform-ci-005118` | `450b2712b219c3cbdd38e5cab668a90493ba6930` |
| `agent/m2-pq-trees-005118` | `e27454db246e6222f628f7afba3f4a782aff0936` |
| `agent/m2-puiseux-platform-004868` | `ad5296847a9c9b9e1cb21ccee2d1e52d9a778bbb` |
| `agent/m2-puiseux-series` | `87e285b8a3ff59d9131383ac0b604af16b37bd94` |
| `agent/m2-randstate-000691` | `1d69a8c228f85faf750da93a8e8f49a3afce0f93` |
| `agent/m2-ribbon-graph-001054` | `c67f3bf825493a5da67380cd4edbb95a99bfd707` |
| `agent/m2-super-tableau-003774` | `8a28945c8ca10f1142cf880bf65b889eb5d82f0b` |
| `agent/m2-ternary-quadratic` | `fb473c8c03943e395b603965431ec86f744c7fa2` |
| `agent/m2-toric-ideal-protocol` | `3777cf4d3f56a8bc97397f9ec387effddb7b6cbf` |
| `agent/matrix-integer-dense-m2` | `c053f5d07027f50161f9171bc1e10987a49be4cb` |
| `agent/moment-angle-complex-feasibility` | `bb8e9f2c57d3eba328e21a078f147106125e6ee3` |
| `agent/padic-generic-000409-feasibility` | `892689a8f99f19407c5e2e6932cc6b45d3d90916` |
| `agent/plot-misc-m2` | `fb0103035a191f5435736d35ad2d0286d374438f` |
| `agent/polynomial-ideal-protocol-feasibility` | `51f41b470d1a7a612c97b7a11375e933060e70b5` |
| `agent/review-padic-generic-000409` | `19e6de3eb7bfa41078919099feb435d4dfa2848c` |
| `agent/riemann-calculus-feasibility` | `510f9fc90e2309126f444a2ec8f5d13bb2b8ac79` |
| `agent/sage-compatibility-m2-pilot` | `0c0dbfe11605dd32498fdc7dfa8b789264aa5d5e` |
| `agent/sage-compatibility-survey` | `10fb1b65ea55f21d9d1244e6211895a8283aef07` |
| `agent/sage-object-test-not-implemented` | `ace8deec1cad482681e91b1607652b5c91966b07` |
| `agent/singular-interface-feasibility` | `1f62233d646688180ec3ba8ec349bdeafcedaacb` |
| `agent/transitive-groups-degree-feasibility` | `dd3a761c29b7469f49b905ad29217cbfc7b947e8` |

To inspect the exact closed result without the archive-manifest commit, check
out `agent/sage-compatibility-m2-pilot` or the immutable pilot SHA above.
