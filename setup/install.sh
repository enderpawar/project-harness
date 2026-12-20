#!/usr/bin/env bash
# Installs the project harness for the current user: the harness skill, the global
# instruction block for omp / Codex / Claude Code, and omp settings and agents.
# Safe to rerun; rerun after `git pull` to update. Run with `omp bash setup/install.sh`
# (works on Windows without WSL) or any bash.
set -euo pipefail

SETUP=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
ROOT=$(dirname "$SETUP")
STAMP=$(date +%Y%m%d-%H%M%S)

command -v omp >/dev/null || { echo "omp not found: install it from https://omp.sh first" >&2; exit 1; }
OMP_DIR=$(omp config path | tr -d '\r')
OMP_DIR=${OMP_DIR//\\//}

backup() { [ -s "$1" ] && cp "$1" "$1.bak-harness-$STAMP" || true; }

# Writes the harness block at the top of $1 (replacing any previous block), keeping the rest.
upsert_block() {
	local file=$1 skill=$2 rest
	mkdir -p "$(dirname "$file")"
	touch "$file"
	rest=$(awk '/<!-- project-harness:markdown -->/{skip=1} !skip{print} /<!-- \/project-harness:markdown -->/{skip=0}' "$file" | awk 'NF{p=1} p')
	{
		sed "s|{{SKILL}}|$skill|g" "$SETUP/global-block.md"
		if [ -n "$rest" ]; then printf '\n%s\n' "$rest"; fi
	} >"$file.tmp-harness"
	if cmp -s "$file" "$file.tmp-harness"; then
		rm "$file.tmp-harness"
		echo "instructions (unchanged): $file"
		return
	fi
	backup "$file"
	mv "$file.tmp-harness" "$file"
	echo "instructions: $file"
}

install_skill() {
	mkdir -p "$1/harness"
	cp "$ROOT/HARNESS.md" "$1/harness/SKILL.md"
	echo "skill: $1/harness/SKILL.md"
}

# Prepends `key = value` to a TOML file unless the key is already set (top-level keys must precede sections).
toml_default() {
	local file=$1 key=$2 value=$3
	touch "$file"
	grep -Eq "^[[:space:]]*$key[[:space:]]*=" "$file" && return
	backup "$file"
	{ printf '%s = %s\n' "$key" "$value"; cat "$file"; } >"$file.tmp-harness"
	mv "$file.tmp-harness" "$file"
	echo "codex: $key = $value"
}

# --- omp ---
install_skill "$HOME/.agents/skills"
upsert_block "$OMP_DIR/AGENTS.md" "skill://harness"
mkdir -p "$OMP_DIR/agents"
cp "$SETUP"/omp/agents/*.md "$OMP_DIR/agents/"
echo "agents: $OMP_DIR/agents ($(ls "$SETUP"/omp/agents | tr '\n' ' '))"
mkdir -p "$OMP_DIR/extensions"
cp "$SETUP"/omp/extensions/*.ts "$OMP_DIR/extensions/"
echo "extensions: $OMP_DIR/extensions ($(ls "$SETUP"/omp/extensions | tr '\n' ' '))"

backup "$OMP_DIR/config.yml"
while IFS= read -r line || [ -n "$line" ]; do
	line=${line%$'\r'}
	[[ -z $line || $line == \#* ]] && continue
	omp config set "${line%% *}" -- "${line#* }" >/dev/null
	echo "omp config: ${line%% *}"
done <"$SETUP/omp-settings.txt"

# --- Codex (only when installed) ---
if [ -d "$HOME/.codex" ]; then
	upsert_block "$HOME/.codex/AGENTS.md" '$harness'
	toml_default "$HOME/.codex/config.toml" model_post_turn_compact_threshold_percent 55
	toml_default "$HOME/.codex/config.toml" model_auto_compact_token_limit 142120
fi

# --- Claude Code (only when installed) ---
if [ -d "$HOME/.claude" ]; then
	install_skill "$HOME/.claude/skills"
	upsert_block "$HOME/.claude/CLAUDE.md" "/harness"
	settings="$HOME/.claude/settings.json"
	if ! grep -q CLAUDE_AUTOCOMPACT_PCT_OVERRIDE "$settings" 2>/dev/null; then
		backup "$settings"
		[ -s "$settings" ] || echo '{}' >"$settings"
		perl -MJSON::PP -0777 -i -pe '
			my $j = JSON::PP->new->utf8->pretty->indent_length(2)->canonical;
			my $d = $j->decode($_);
			$d->{env}{CLAUDE_AUTOCOMPACT_PCT_OVERRIDE} = "60";
			$_ = $j->encode($d);
		' "$settings"
		echo "claude: env.CLAUDE_AUTOCOMPACT_PCT_OVERRIDE = 60"
	fi
fi

echo "done. Log in once per PC: /login in omp (Anthropic, OpenAI Codex) and \`gh auth login\` for PRs."
