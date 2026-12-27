# Stage 92 JEPA V2 experimental note

V2 (latent dim 8, linear latent skip + nonlinear residual predictor) is evaluated on the same
20-heldout-pair generalisation split as V1 (seeds 2026–2035, 30 epochs).

Reported V2 results: mean V2 latent MSE 0.09966, mean persistence 0.15119, linear baseline 0.12491
under the V2 target encoder; V2 beat persistence 10/10 and linear 9/10; no collapsed runs.
**Caveat:** V2 uses latent dimension 8 while V1 uses 4, so raw latent MSE values are not directly
comparable across different encoders. A common observable-state decode metric is still required;
V2 superiority over V1 is therefore not claimed here. V1 evidence remains unchanged.
