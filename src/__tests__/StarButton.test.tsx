// @vitest-environment jsdom
import { describe, expect, it } from 'vitest'
import { render, screen } from '@testing-library/react'
import { REPO_URL, SHOW_COUNT_FROM, StarButton, starCountLabel } from '../components/StarButton'

describe('GitHub 星标按钮', () => {
  it('指向本仓库，新窗口打开且不泄露来源页', () => {
    render(<StarButton stars={1} />)
    const a = screen.getByRole('link', { name: /GitHub 上给 bird-world 加星/ })
    expect(a.getAttribute('href')).toBe(REPO_URL)
    expect(a.getAttribute('target')).toBe('_blank')
    expect(a.getAttribute('rel')).toContain('noopener')
  })
  it('星标少于门槛时不显示数字', () => {
    expect(starCountLabel(SHOW_COUNT_FROM - 1)).toBeNull()
    expect(starCountLabel(null)).toBeNull()
    const { container } = render(<StarButton stars={3} />)
    expect(container.querySelector('.star__count')).toBeNull()
  })
  it('到门槛后显示数字，读屏文字里也带上', () => {
    render(<StarButton stars={1234} />)
    expect(screen.getByText('1,234')).toBeTruthy()
    expect(screen.getByRole('link', { name: /已有 1,234 个星标/ })).toBeTruthy()
  })
})
