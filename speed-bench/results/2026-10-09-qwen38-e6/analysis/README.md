# E6 offline evidence helpers

These helpers read completed evidence. They do not build, run inference, manage servers, or measure new performance. Root owns all model/GPU execution.

`gdn_analysis.py` validates the opt-in synchronized observer's full ordered record set and compares complete float32 frontiers to the E5 original controls. Use repeated `--case LABEL START CONTROL_DIR CAPTURE_DIR`, then `--json-out PATH --markdown-out PATH`. Observer buckets include encoding and waits and alter command overlap; they are attribution, excluded from acceptance throughput. Q/k physical traffic and load stalls were not measured.

`nsg_analysis.py SCREEN_DIR... --json-out PATH --markdown-out PATH` validates each synthetic screen's five ordered arms, exact-oracle status, source/binary/shader identity, declared input shape, local original pre/post anchors, and timing policy. It reports ratios within each case and block. The 20-repeat first block and 100-repeat reverse block have different durations; batched repeats evolve recurrent state and are not independent samples. They are descriptive screening evidence.

`model_campaign.py --block LABEL RUN0 RUN1 RUN2 RUN3 [--block ...] --json-out PATH --markdown-out PATH` validates completed NSG1/2 ABBA or BAAB blocks. It requires one unchanged uninstrumented binary, shader, corpus, input and session policy across the campaign; output paths and the existing prefill NSG environment value are the allowed differences. It requires warmed fresh prefill, then live +512/+2048/+8192 appends and zero generation. All four complete finite float32 frontiers and metadata must match exactly across every arm. It reconstructs duration from rounded CSV rates, computes per-block arithmetic-mean duration ratios, and reports geometric means of block ratios per frontier. Run different corpora or initial-context sizes separately.

Two ordered blocks do not establish stationarity, a confidence interval, equivalence, or a no-regression margin. A zero-generation whole-model environment screen does not qualify decode, sampled MTP, checkpoint/state restoration, vision, native frontiers, or server/lifecycle behavior, and does not itself select a source/default change. No shared-key-head staging implementation was prepared because its proposed physical-load mechanism remains unmeasured.

The helper source is separate from the frozen observer and scan oracle; editing analysis does not change their source identities or captured arithmetic.
