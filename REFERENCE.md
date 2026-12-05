# Research reference: CleanAgent

Local paper copy: `docs/CleanAgent_2403.08291v4.pdf`.

Qi, Danrui, Zhengjie Miao, and Jiannan Wang. “CleanAgent: Automating Data Standardization with LLM-based Agents.” arXiv:2403.08291v4, June 2, 2025. https://arxiv.org/abs/2403.08291.

The paper describes type-specific standardization APIs and a workflow with a Chat Manager, Column-type Annotator, Python Programmer, and Code Executor. Its standardization pattern is Split–Validate–Transform, and execution errors can be returned through the orchestrator for another attempt.

This student MVP adapts those ideas to a safety-constrained design: the programmer role creates a plan containing only named, allow-listed functions; the executor never runs generated Python. The current implementation is deterministic and does not claim to reproduce the paper's LLM agents or experimental results. A direct-LLM benchmark remains unmeasured until a fixed evaluation set and model configuration are available.