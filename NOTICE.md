# Sources and attribution

- LoCoMo: Maharana et al., **Evaluating Very Long-Term Conversational Memory of LLM Agents**, ACL 2024. https://aclanthology.org/2024.acl-long.747/
- Official data and evaluation reference: https://github.com/snap-research/locomo , revision `3eb6f2c585f5e1699204e3c3bdf7adc5c28cb376`. LoCoMo data and derived excerpts retain **CC BY-NC 4.0**; see `docs/LOCOMO_LICENSE.txt`. Raw data is downloaded rather than committed. Pilot and final manifests, output records, and review sheets contain attributed benchmark excerpts and retain the same attribution and noncommercial license.
- Embeddings: https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2 , revision `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`; model card lists Apache-2.0.
- Sentence Transformers: https://sbert.net/ . Used for local normalized embeddings and cosine retrieval.
- DeepSeek API: https://api-docs.deepseek.com/ and https://api-docs.deepseek.com/guides/json_mode . API model IDs checked on 2026-11-04 and 2026-11-16. The final direct-provider run returned `deepseek-flash`; this hosted alias is not an immutable model checkpoint.
- HKUST GenAI API (historical school-provider pilot): https://itso.hkust.edu.hk/services/general-it-services/generative-ai-tools/hkust-genai-api-service/integration-ai-tools . Authenticated model-list and JSON-generation checks on 2026-11-04 confirmed `deepseek/deepseek-v4-flash` at the school's gateway; historical direct-provider results are retained separately.
- Course requirements: https://cqf.io/ARIN5203/project.html . Check Canvas for the current cohort's dates.
- Final report style: the [course-linked Overleaf template](https://www.overleaf.com/latex/templates/cvpr2022-official-latex-template/bphmxkmtqzjh) displays “CVPR 2026 Submission Template”. The final uses the [2026 official author-kit style](https://github.com/cvpr-org/author-kit/blob/caa4202bcda91949a3dedb803a0d79f8008d4d70/cvpr.sty), unmodified, in its numbered author-visible mode. The historical milestone used a different release.

The pipeline code is newly implemented for this course project. Its normalized token F1 is deliberately labeled **custom**, not a reproduction of LoCoMo's category-specific stemmed F1 scorer. Category mapping is 1 multi-hop, 2 temporal, 3 open-domain, 4 single-hop, 5 adversarial; do not infer IDs from their order in the paper.

Proposal background reading (not reproduced implementations):
- Park et al., Generative Agents: https://arxiv.org/abs/2304.03442
- Packer et al., MemGPT: https://arxiv.org/abs/2310.08560

Development assistance: an AI coding assistant contributed to implementation, experiment orchestration, documentation, initial evidence judgments and manuscript preparation. The authors confirmed separate halves of the aligned audit. The final analysis uses those confirmed judgments; the earlier model-only audit is archived separately.
