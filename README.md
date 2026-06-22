# Scripts

This directory contains utility scripts for running Codex from a public server
while keeping the model API key and outbound API access on an intranet machine.

## `openai_proxy.py`

`openai_proxy.py` starts a local OpenAI-compatible reverse proxy. It listens on
the intranet machine and injects `OPENAI_API_KEY` before forwarding requests to
the upstream API.

Default behavior:

```text
127.0.0.1:8080 -> https://llmapi.roboscience.xyz:443
```

Start the proxy on the intranet machine:

```bash
export OPENAI_API_KEY='your-api-key'
./openai_proxy.py
```

Optional arguments:

```bash
./openai_proxy.py \
  --host 127.0.0.1 \
  --port 8080 \
  --upstream-host llmapi.roboscience.xyz \
  --upstream-port 443
```

Health check:

```bash
curl http://127.0.0.1:8080/healthz
```

Expected output:

```text
ok
```

## SSH Reverse Tunnel

Keep this command running on the intranet machine:

```bash
ssh -N \
  -R 127.0.0.1:8022:gitlab.roboscience.xyz:22 \
  -R 127.0.0.1:18080:127.0.0.1:8080 \
  junyuan@101.69.96.49
```

This creates two listeners on the public server:

```text
127.0.0.1:8022  -> intranet GitLab SSH
127.0.0.1:18080 -> intranet model API proxy
```

Test from the public server:

```bash
curl http://127.0.0.1:18080/healthz
curl http://127.0.0.1:18080/v1/models
```

## Codex Configuration On The Public Server

Configure Codex to use the tunnel endpoint:

```toml
model_provider = "internal_openai_proxy"

[model_providers.internal_openai_proxy]
name = "Internal OpenAI proxy"
base_url = "http://127.0.0.1:18080/v1"
wire_api = "responses"
```

Add a `model` value that exists in `/v1/models`, for example:

```toml
model = "codex/gpt-5.5"
```

## GitHub SSH Remote With A Specific Key

Use SSH host aliases to choose a specific GitHub key.

Example `~/.ssh/config`:

```sshconfig
Host github-qq
    HostName github.com
    User git
    IdentityFile ~/.ssh/id_ed25519_1257201647_qq
    IdentitiesOnly yes
```

Then set the repository remote:

```bash
git remote set-url origin git@github-qq:magicianqaq/ai-untils.git
git push -u origin master
```
