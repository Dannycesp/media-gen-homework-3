"""LOCAL: open the GPU as soon as Python starts, before any weights are read.

On our local machine the CPU and GPU share one memory. When a script first reads gigabytes of weights
and only then touches the GPU, as the course's worker does, CUDA answers "out of memory" with 50 GB
available. One small allocation at the start avoids it. An H100 has its own memory and needs none.
"""

import torch

if torch.cuda.is_available():
    torch.empty(1, device="cuda")
