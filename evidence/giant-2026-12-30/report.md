# 15 computers, one AI at a time

2026-12-30. 30 cores, 233 GB of memory, 4.6 trillion operations per second in all. No chain: the pay of each machine was computed, not written.

| Model | Billions of numbers | File | Machines | Lines | Alone, tokens/s | Most, tokens/s | People at once | Layers checked | Right answers |
|---|---:|---|---:|---|---:|---:|---:|---|---|
| Qwen3.5 0.8B | 0.8 | 1 GB, Q8_0 | 14 | 3 + 4 + 3 + 4 | 20.3 | 164.9 | 61 | 14 of 14 machines, 0 refused | 2 of 3 |
| DeepSeek V4 Flash | 291 | 97 GB, UD-Q2_K_XL | 14 | 14 | 0.8 | 3.7 | 21 | 14 of 14 machines, 0 refused | 3 of 3 |

## Qwen3.5 0.8B

> Imagine a giant computer that is made of many tiny, colorful computers. Each tiny computer is like a small layer in a big picture. Together, all these tiny computers work together to make one big picture.

- Loaded in 21 s.
- Reading: 583 tokens in 2.42 s.
- A machine killed in the middle of an answer: {'moved': True, 'finished': True, 'longest_wait_s': 2.08, 'characters': 502, 'characters_before': 118, 'right_next_word': True, 'same_characters': 233, 'same_characters_with_nobody_killed': 502}.
- A cheater: {'caught': True, 'seconds': 5.8, 'others_accused': 0}.

## DeepSeek V4 Flash

> Imagine a giant robot made of many smaller robots. Each small robot holds one part of the robot's brain, like a memory or a thinking step. When they all work together, passing information from one to the next, they act like one huge, smart computer.

- Loaded in 78 s.
- Reading: 573 tokens in 33.8 s.
- A machine killed in the middle of an answer: {'skipped': 'a single line holds this model: nobody could take over'}.
