# Workflow watchdog freschezza v553 — da applicare da Sergio una volta sola
Muse non ha permesso Workflows. Creare su GitHub il file `.github/workflows/freshness-watchdog.yml` con contenuto sotto (Add file > Create new file), commit su main. Poi Actions > Freshness watchdog > Run workflow per prova.
```yaml
name: Freshness watchdog
on:
  schedule:
    - cron: "15 */6 * * *"
  workflow_dispatch:
permissions:
  contents: read
  issues: write
jobs:
  watchdog:
    runs-on: ubuntu-latest
    timeout-minutes: 5
    steps:
      - uses: actions/checkout@v5
      - name: Dead-man snapshot >36h
        env:
          GH_TOKEN: ${{ secrets.GITHUB_TOKEN }}
        run: |
          set -e
          gh label create alert --color B60205 --description "Freschezza dati Trading" --force
          eta=$(python3 - <<'PY'
          import json,datetime
          d=json.load(open('data/data.json'))
          t=datetime.datetime.fromisoformat(d['updated_at'].replace('Z','+00:00'))
          print((datetime.datetime.now(datetime.timezone.utc)-t).total_seconds()/3600)
          PY
          )
          echo "eta snapshot ore: $eta"
          aperta=$(gh issue list --state open --label alert --limit 1 --json number --jq '.[0].number // empty')
          stale=$(python3 -c "print(1 if float('$eta')>36 else 0)")
          if [ "$stale" = "1" ] && [ -z "$aperta" ]; then
            gh issue create --title "Snapshot Trading fermo oltre 36h" --label alert --body "data/data.json updated_at oltre 36h: nessun run riuscito. Controllare scheduler esterno e Actions update-data."
          elif [ "$stale" = "0" ] && [ -n "$aperta" ]; then
            gh issue close "$aperta" --comment "Snapshot fresco: watchdog chiude."
          fi
```
