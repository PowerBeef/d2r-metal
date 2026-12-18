---
name: renderer-checks
description: Plan and implement Metal and MetalFX diagnosis, recording and scene stability checks.
---
Separate scheduled, generated, rendered and displayed frames. Match a captured payload to its submission ticket even on reordered callbacks. Signal completion only after all writes finish. Handle invalid geometry, device errors, missing frames and short writes. Keep the present path nonblocking. For stalls record oldest unfinished submission, resource use and build stages. Compare Full, rays off and interpolation off independently on identical routes. Separate startup returns to menu from GPU stalls. Verify real and generated triplets at moving edges. Keep validation and captures out of timed comparisons.
