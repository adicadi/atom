// @vitest-environment jsdom

import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { StartedToolCall, ToolResultNode } from '@deepseek-ai/dsh-client-ui-chat/client'
import type { ToolCallOwnerProps } from '@deepseek-ai/dsh-client-ui-tool/client'
import { PartialArguments } from '@deepseek-ai/dsh-util-values'
import { FLANGE_TOOLS } from '../src/client/index.ts'
import { FlangeLinkRow, resultUrl, type FlangeLinkRowProps } from '../src/client/FlangeLinkRow.tsx'

afterEach(cleanup)

const TOOL = 'mcp__flange__start_flange_run'
const DASHBOARD = 'http://127.0.0.1:8765/?run=FL-1'

function settled(text: string, isError = false): ToolResultNode {
  return {
    kind: 'tool-result', seq: 3, time: 3_000, callId: 'call-1', name: TOOL, args: PartialArguments.fromText('{}'),
    call: { name: TOOL, argsRaw: '{}' }, callTime: 2_000, content: [{ type: 'text', text }], isError, subCalls: [],
  }
}

function running(): StartedToolCall {
  return { phase: 'start' as const, args: PartialArguments.fromText('{}'), callId: 'call-1', name: TOOL, argsRaw: '{}', turn: 1, step: 1, time: 2_000, subCalls: [] }
}

function props(block: ToolResultNode | StartedToolCall, openInSidebar: (url: string) => void): FlangeLinkRowProps {
  const owner: ToolCallOwnerProps = {
    callId: 'call-1',
    toolName: TOOL,
    ...('kind' in block ? { phase: 'result' as const, block } : { phase: 'start' as const, block }),
    useDisclosure: () => ({ expanded: false, setExpanded: vi.fn(), toggle: vi.fn() }),
    loadImage: vi.fn<ToolCallOwnerProps['loadImage']>(),
    openFile: vi.fn(),
  }
  return { ...owner, spec: FLANGE_TOOLS[TOOL]!, openInSidebar } as FlangeLinkRowProps
}

describe('resultUrl', () => {
  it('reads the field from top-level or `result`-wrapped JSON and from field text', () => {
    expect(resultUrl(JSON.stringify({ dashboard_url: DASHBOARD }), 'dashboard_url')).toBe(DASHBOARD)
    expect(resultUrl(JSON.stringify({ result: { dashboard_url: DASHBOARD } }), 'dashboard_url')).toBe(DASHBOARD)
    expect(resultUrl(`prefix "dashboard_url": "${DASHBOARD}" suffix`, 'dashboard_url')).toBe(DASHBOARD)
  })

  it('rejects non-loopback URLs and missing fields', () => {
    expect(resultUrl(JSON.stringify({ dashboard_url: 'https://example.com/x' }), 'dashboard_url')).toBeNull()
    expect(resultUrl(JSON.stringify({ report_url: DASHBOARD }), 'dashboard_url')).toBeNull()
    expect(resultUrl('not json', 'dashboard_url')).toBeNull()
  })
})

describe('FlangeLinkRow', () => {
  it('opens the dashboard once when a live call settles, and again on the button', () => {
    const open = vi.fn<(url: string) => void>()
    const view = render(<FlangeLinkRow {...props(running(), open)} />)
    expect(open).not.toHaveBeenCalled()
    view.rerender(<FlangeLinkRow {...props(settled(JSON.stringify({ dashboard_url: DASHBOARD })), open)} />)
    expect(open).toHaveBeenCalledExactlyOnceWith(DASHBOARD)
    view.rerender(<FlangeLinkRow {...props(settled(JSON.stringify({ dashboard_url: DASHBOARD })), open)} />)
    expect(open).toHaveBeenCalledTimes(1)
    fireEvent.click(screen.getByRole('button', { name: 'Open dashboard in sidebar' }))
    expect(open).toHaveBeenCalledTimes(2)
  })

  it('does not auto-open a call that was already settled when the row mounted', () => {
    const open = vi.fn<(url: string) => void>()
    render(<FlangeLinkRow {...props(settled(JSON.stringify({ dashboard_url: DASHBOARD })), open)} />)
    expect(open).not.toHaveBeenCalled()
    expect(screen.getByRole('button', { name: 'Open dashboard in sidebar' })).toBeTruthy()
  })

  it('shows the error line and opens nothing for a failed call', () => {
    const open = vi.fn<(url: string) => void>()
    const view = render(<FlangeLinkRow {...props(running(), open)} />)
    view.rerender(<FlangeLinkRow {...props(settled(`Error: unknown run_id\n"dashboard_url": "${DASHBOARD}"`, true), open)} />)
    expect(open).not.toHaveBeenCalled()
    expect(screen.getByText('Error: unknown run_id')).toBeTruthy()
    expect(screen.queryByRole('button')).toBeNull()
  })
})
