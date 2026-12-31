title: blin, the manual
description: The manual of the blin command: every option, files, variables and examples.
---
# blin, the manual

`blin` lends this computer to BLIN's test network, and shows what it does.

```
blin [-h] [--plain] [--memory MIB] [--name NAME] [--cpu] [--card N]
     [--threads N] [--port PORT] [--key] [--version]
     [--validator wss://HOST/ws]
```

## Options

| Option | |
|---|---|
| `--memory MIB` | Memory lent to BLIN. By default 1024, or that of the graphics card if it has its own |
| `--name NAME` | The name shown on the network. By default `Mac`, `Raspberry Pi` or `Linux PC` |
| `--card N` | Only use this graphics card, the first one being 0. By default, all of them |
| `--cpu` | Do not use the graphics card |
| `--threads N` | Threads of the processor. By default, all cores |
| `--port PORT` | A port of this machine that can be reached from the internet. Its neighbours on the line then talk to it directly, which is faster |
| `--plain` | Plain lines instead of the live view: for a server, a service or a log |
| `--key` | Print an address and a key, valid for an hour, to ask the network your own questions while `blin` runs in another window |
| `--validator URL` | Work for this validator, without looking for one on chain |
| `--version` | Print the version |
| `-h`, `--help` | Print the help |

## Examples

Lend 8 GiB, under a name of your choice:

```sh
blin --memory 8192 --name "Workshop PC"
```

On a server, without a screen:

```sh
nohup blin --plain > blin.log 2>&1 &
```

One card of a server that has several:

```sh
blin --card 0
```

Use the model you serve, in any program that speaks OpenAI's API:

```sh
blin --key
```

## Files

| Path | |
|---|---|
| `~/.config/blin` | The key of this machine. Copy it to keep your place, share it with nobody |
| `~/.local/share/blin` | The program and its engine |
| `~/.cache/blin/models` | The layers that this machine downloaded. `BLIN_MODELS` puts them elsewhere |
| `~/.local/bin/blin` | The command |

## Variables

Read by the installer: `BLIN_DIR` for the folder of the program, `BLIN_BIN` for that of the command, `BLIN_REPO` for another copy of the sources.
