---
description: 'Implement or improve VirtualDJ-style advanced metadata editing in this repository.'
name: 'implement-advanced-tag-editor'
agent: 'agent'
tools: ['search', 'read', 'edit', 'execute', 'problems']
argument-hint: 'Describe the specific enhancement (fields, mapping, UX, or validation)'
---

# Implement Advanced Tag Editor

## Objective
Implement the requested advanced metadata editing enhancement with minimal, production-safe changes.

## Inputs
- User request: ${input:request:Describe the exact metadata editor change needed}

## Workflow
1. Identify impacted files and current behavior.
2. Implement smallest complete change that satisfies request.
3. Preserve existing parsing, tagging, and rename workflows.
4. Validate changed paths with targeted checks.
5. Summarize files changed, risk notes, and next recommended step.

## Output Requirements
- Complete implementation in repository files.
- Concise summary with changed files and validation outcome.
- Call out any format limitations clearly.
