- Quantified at 16:15: the filler load (vllm bench serve, conc×1000 prompts) starts slowly. After the 1.7B finishes measuring, it takes 12–14 s (light / mixed) before any load arrives; under saturated, none arrives within 28 s (it is still generating prompts), so about 27% of the 4B window is solo. In this cell the 4B numbers understate the co-location loss; the 1.7B numbers are unaffected. Rerun later with lib/filler.py.

The raw local artifacts were deleted by mistake during the 12-01 cleanup; only this committed record is left.
