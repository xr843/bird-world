/**
 * 站标：印章红方框里，一只鸟停在细枝上（原创线稿，与 public/favicon.svg 同一图形）。
 * 纯装饰，读屏由外层链接的 aria-label 负责。
 */
export function BrandMark({ size = 40 }: { size?: number }) {
  return (
    <svg
      className="brand__mark"
      width={size}
      height={size}
      viewBox="0 0 40 40"
      aria-hidden="true"
      focusable="false"
    >
      <rect x="0.5" y="0.5" width="39" height="39" rx="4" fill="var(--seal)" />
      <rect x="3.5" y="3.5" width="33" height="33" rx="2" fill="none" stroke="var(--on-seal)" strokeWidth="1.1" />
      {/* 细枝 */}
      <path d="M7.5 30.2 Q19 27.6 32.5 29.4" fill="none" stroke="var(--on-seal)" strokeWidth="1.5" strokeLinecap="round" />
      <path d="M25.8 29.1 q2.2 -2.6 4.6 -3.3" fill="none" stroke="var(--on-seal)" strokeWidth="1.1" strokeLinecap="round" />
      {/* 鸟：头、身、尾一体 */}
      <path
        d="M27.6 13.2 a4.3 4.3 0 0 0 -7.1 2.9 C15.9 17 12.6 20.4 12.3 24.4 L7.8 28.4 L13.6 26.9
           C15.4 27.9 18 28.1 20.6 27.4 C25 26.2 27.9 22.6 28.2 18.2 L31.7 16.2 L28.3 15.6 Z"
        fill="var(--on-seal)"
      />
      {/* 眼 */}
      <circle cx="25.9" cy="14.6" r="0.95" fill="var(--seal)" />
      {/* 翼线 */}
      <path d="M15.2 22.6 C18.2 21.3 21.4 21.5 23.8 23.2" fill="none" stroke="var(--seal)" strokeWidth="0.9" strokeLinecap="round" />
      {/* 脚 */}
      <path d="M19.4 27.6 l0.5 1.6 M22 27 l0.6 1.9" stroke="var(--on-seal)" strokeWidth="0.9" strokeLinecap="round" />
    </svg>
  )
}
