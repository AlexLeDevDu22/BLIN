# 15 computers, one AI at a time

2026-12-31. 30 cores, 234 GB of memory, 4.1 trillion operations per second in all. No chain: the pay of each machine was computed, not written.

| Model | Billions of numbers | File | Machines | Lines | Alone, tokens/s | Most, tokens/s | People at once | Layers checked | Right answers |
|---|---:|---|---:|---|---:|---:|---:|---|---|
| Qwen3.5 0.8B | 0.8 | 1 GB, Q8_0 | 14 | 3 + 4 + 3 + 4 | 18.19 | 186.1 | 63 | 14 of 14 machines, 0 refused | 2 of 3 |
| DeepSeek V4 Flash | 291 | 97 GB, UD-Q2_K_XL | 14 | 14 | 0.69 | 4.3 | 25 | 14 of 14 machines, 0 refused | 3 of 3 |

## Qwen3.5 0.8B

> Imagine a giant computer that is made of many tiny, colorful computers. Each tiny computer is like a small layer in a big picture. Together, all these tiny computers work together to make one big picture.

- Loaded in 21 s.
- Reading: 583 tokens in 2.45 s.
- A machine killed in the middle of an answer: {'moved': True, 'finished': True, 'longest_wait_s': 2.27, 'characters': 413, 'characters_before': 89, 'right_next_word': True, 'same_characters': 389, 'same_characters_with_nobody_killed': 413}.
- An answer with its receipt: a layer of 3 machines of 3 computed again, and right.
- A cheater: {'caught': True, 'seconds': 9.7, 'others_accused': 0}.

## DeepSeek V4 Flash

> Imagine a giant robot made of many smaller robots. Each small robot holds one part of the robot's brain, like a memory or a thinking step. When they all work together, passing information from one to the next, they act like one huge, smart computer.

- Loaded in 75 s.
- Reading: 573 tokens in 33.27 s.
- A machine killed in the middle of an answer: {'skipped': 'a single line holds this model: nobody could take over'}.
- An answer with its receipt: a layer of 14 machines of 14 computed again, and right.
