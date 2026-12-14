$ErrorActionPreference = 'Stop'
Push-Location task1-knowledge-brain
python -m pytest -q
Pop-Location
Push-Location task2-inbox-agent
npm install
npm run typecheck
npm test
Pop-Location
Push-Location task3-meeting-to-scope
python -m pytest -q
Pop-Location
Write-Host 'All available test commands completed.'
