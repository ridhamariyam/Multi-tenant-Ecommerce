/*
 * Original illustrations for the Ecommee website, drawn for it (no outside
 * source, no licence to track). One style: ink-navy 3px rounded strokes, kasavu
 * gold accents, pale mist panels. Decorative unless given a title.
 */
const INK = '#001462';
const GOLD = '#C9A043';
const SOFT = '#ECDCAB';
const MIST = '#EEF1FA';

type Props = Readonly<{ title?: string; className?: string }>;

function Frame({ title, className, children, viewBox = '0 0 320 240' }: Props & Readonly<{ children: React.ReactNode; viewBox?: string }>) {
  return (
    <svg className={className} viewBox={viewBox} role={title ? 'img' : undefined} aria-hidden={title ? undefined : true} fill="none" stroke={INK} strokeWidth="3" strokeLinecap="round" strokeLinejoin="round">
      {title && <title>{title}</title>}
      {children}
    </svg>
  );
}

/** Messy DMs on the left become a tidy order list on the right. */
export function DmsToOrders(props: Props) {
  return (
    <Frame {...props}>
      <rect x="8" y="20" width="304" height="200" rx="26" fill={MIST} stroke="none" />
      <g transform="rotate(-6 70 80)">
        <path d="M30 52h88a10 10 0 0 1 10 10v18a10 10 0 0 1-10 10H50l-14 10V90h-6a10 10 0 0 1-10-10V62a10 10 0 0 1 10-10Z" fill="#fff" />
        <path d="M40 66h60M40 77h36" strokeWidth="2.5" />
      </g>
      <g transform="rotate(5 80 140)">
        <path d="M42 116h78a10 10 0 0 1 10 10v16a10 10 0 0 1-10 10h-6v10l-14-10H42a10 10 0 0 1-10-10v-16a10 10 0 0 1 10-10Z" fill="#fff" />
        <path d="M50 129h50M50 139h28" strokeWidth="2.5" />
      </g>
      <path d="M36 176h70a8 8 0 0 1 8 8v8a8 8 0 0 1-8 8H50l-10 8v-8h-4a8 8 0 0 1-8-8v-8a8 8 0 0 1 8-8Z" fill="#fff" />
      <path d="M44 188h40" strokeWidth="2.5" />
      <path d="M140 120h36" stroke={GOLD} strokeWidth="6" />
      <path d="M140 132h36" stroke={GOLD} strokeWidth="2.5" />
      <path d="m170 110 14 16-14 16" />
      <rect x="196" y="46" width="98" height="150" rx="14" fill="#fff" />
      <path d="M196 72h98" />
      <circle cx="210" cy="59" r="3" fill={INK} stroke="none" />
      {[92, 124, 156].map(y => (
        <g key={y}>
          <rect x="208" y={y - 10} width="20" height="20" rx="6" fill={SOFT} stroke="none" />
          <path d={`m212 ${y} 4 4 8-8`} strokeWidth="2.5" />
          <path d={`M236 ${y - 4}h44M236 ${y + 5}h26`} strokeWidth="2.5" />
        </g>
      ))}
    </Frame>
  );
}

/** A parcel being packed: the order is ready to go. */
export function Parcel(props: Props) {
  return (
    <Frame {...props}>
      <rect x="8" y="20" width="304" height="200" rx="26" fill={MIST} stroke="none" />
      <path d="M86 98 160 70l74 28v86l-74 28-74-28V98Z" fill="#fff" />
      <path d="m86 98 74 28 74-28M160 126v86" />
      <path d="m120 84 74 28v26" stroke={GOLD} strokeWidth="8" />
      <rect x="178" y="146" width="42" height="28" rx="5" fill={SOFT} stroke={INK} transform="rotate(-20 199 160)" />
      <path d="M186 158h22M186 166h14" strokeWidth="2.5" transform="rotate(-20 199 160)" />
      <path d="M60 188c10-6 20-6 30 0M246 66l8-8M258 80h10M240 54V44" strokeWidth="2.5" />
    </Frame>
  );
}

/** A phone showing a little shop: the store on a customer's phone. */
export function StorePhone(props: Props) {
  return (
    <Frame {...props}>
      <rect x="8" y="20" width="304" height="200" rx="26" fill={MIST} stroke="none" />
      <rect x="112" y="30" width="96" height="180" rx="18" fill="#fff" />
      <path d="M146 42h28" strokeWidth="2.5" />
      <path d="M124 60h72" />
      <path d="M124 60l4-8h64l4 8" fill={SOFT} />
      <path d="M124 60v0" />
      {[0, 1].map(r =>
        [0, 1].map(c => (
          <g key={`${r}${c}`}>
            <rect x={124 + c * 38} y={74 + r * 62} width="34" height="40" rx="6" fill={c === r ? SOFT : MIST} />
            <path d={`M${128 + c * 38} ${122 + r * 62}h22`} strokeWidth="2.5" />
          </g>
        )),
      )}
      <rect x="124" y="194" width="72" height="0.1" />
      <path d="M232 104h36a8 8 0 0 1 8 8v14a8 8 0 0 1-8 8h-20l-12 9v-9h-4a8 8 0 0 1-8-8v-14a8 8 0 0 1 8-8Z" fill="#fff" />
      <path d="m242 118 6 6 12-12" stroke={GOLD} strokeWidth="3.5" />
      <path d="M52 150h40M52 162h28" strokeWidth="2.5" />
      <path d="M40 120h60v56H40z" fill="#fff" />
      <path d="M40 120l8-14h44l8 14" fill={SOFT} />
      <path d="M62 176v-22h16v22" />
    </Frame>
  );
}

/** Kerala: a coconut palm by the backwaters, with a map pin. */
export function KeralaPalm(props: Props) {
  return (
    <Frame {...props}>
      <rect x="8" y="20" width="304" height="200" rx="26" fill={MIST} stroke="none" />
      <path d="M8 176c40-10 80 6 120-2s72-14 112-4 56 8 72 4v26a26 26 0 0 1-26 26H34A26 26 0 0 1 8 200Z" fill="#fff" stroke="none" />
      <path d="M40 184c30-6 60 6 92 0M170 194c34-6 70 6 110-2" strokeWidth="2.5" />
      <path d="M120 186c4-40 2-80 20-112" strokeWidth="4" />
      <path d="M140 74c-20-10-46-6-60 10M140 74c-6-20-24-34-46-34M140 74c8-22 30-32 52-28M140 74c22-6 44 4 54 24M140 74c-2 20 8 40 24 50" />
      <circle cx="146" cy="80" r="4" fill={GOLD} stroke="none" />
      <circle cx="136" cy="82" r="4" fill={GOLD} stroke="none" />
      <path d="M242 52c-14 0-24 10-24 23 0 18 24 39 24 39s24-21 24-39c0-13-10-23-24-23Z" fill={SOFT} />
      <circle cx="242" cy="75" r="8" fill="#fff" />
    </Frame>
  );
}

/** Two shops linked: one business brings another. */
export function TwoShops(props: Props) {
  return (
    <Frame {...props}>
      <rect x="8" y="20" width="304" height="200" rx="26" fill={MIST} stroke="none" />
      {[60, 196].map(x => (
        <g key={x}>
          <path d={`M${x} 110h64v70H${x}z`} fill="#fff" />
          <path d={`M${x - 6} 110l10-24h56l10 24`} fill={SOFT} />
          <path d={`M${x + 22} 180v-30h20v30`} />
        </g>
      ))}
      <path d="M134 120c20-22 32-22 52 0" stroke={GOLD} strokeWidth="5" />
      <path d="m178 108 8 12-14 4" />
      <circle cx="160" cy="68" r="16" fill="#fff" />
      <path d="M152 68h16M160 60v16" />
    </Frame>
  );
}

const WA = '#167A42';

/** A product page's "Order on WhatsApp" button becoming a chat with the product and size. */
export function WhatsAppOrder(props: Props) {
  return (
    <Frame {...props}>
      <rect x="8" y="20" width="304" height="200" rx="26" fill={MIST} stroke="none" />
      <rect x="40" y="34" width="104" height="176" rx="18" fill="#fff" />
      <rect x="54" y="52" width="76" height="70" rx="8" fill={SOFT} stroke="none" />
      <path d="M78 74h28M78 86h28M78 98h28" stroke={GOLD} strokeWidth="5" />
      <path d="M56 136h56M56 146h30" strokeWidth="2.5" />
      <rect x="54" y="158" width="76" height="16" rx="8" />
      <rect x="54" y="180" width="76" height="18" rx="9" fill={WA} stroke={WA} />
      <path d="M68 189h48" stroke="#fff" strokeWidth="2.5" />
      <path d="m150 150 26-30" stroke={GOLD} strokeWidth="4" strokeDasharray="2 8" />
      <path d="M186 58h96a10 10 0 0 1 10 10v44a10 10 0 0 1-10 10h-70l-16 12v-12h-10a10 10 0 0 1-10-10V68a10 10 0 0 1 10-10Z" fill="#fff" />
      <rect x="194" y="68" width="30" height="30" rx="6" fill={SOFT} stroke="none" />
      <path d="M232 74h44M232 86h30M196 108h50" strokeWidth="2.5" />
      <path d="M222 140h60a10 10 0 0 1 10 10v12a10 10 0 0 1-10 10h-8v10l-14-10h-38a10 10 0 0 1-10-10v-12a10 10 0 0 1 10-10Z" fill="#E3F3EA" stroke={WA} />
      <path d="m236 156 6 6 12-12" stroke={WA} strokeWidth="3.5" />
    </Frame>
  );
}

/** Checkout payment choices: UPI, card, cash on delivery. */
export function PayOptions(props: Props) {
  const rows = [
    { y: 62, on: true },
    { y: 112, on: false },
    { y: 162, on: false },
  ];
  return (
    <Frame {...props}>
      <rect x="8" y="20" width="304" height="200" rx="26" fill={MIST} stroke="none" />
      <rect x="54" y="38" width="212" height="164" rx="16" fill="#fff" />
      {rows.map(({ y, on }, i) => (
        <g key={y}>
          <rect x="68" y={y - 14} width="184" height="40" rx="10" stroke={on ? INK : '#9AA2C3'} strokeWidth={on ? 3 : 2} fill={on ? '#F3F5FB' : '#fff'} />
          <circle cx="88" cy={y + 6} r="7" stroke={on ? INK : '#9AA2C3'} strokeWidth="2.5" />
          {on && <circle cx="88" cy={y + 6} r="3.5" fill={INK} stroke="none" />}
          {i === 0 && <path d={`M106 ${y + 6}h36`} strokeWidth="2.5" />}
          {i === 0 && <path d={`m214 ${y - 2} 10 8-10 8M232 ${y - 2}l10 8-10 8`} stroke={GOLD} strokeWidth="3" />}
          {i === 1 && <rect x="106" y={y - 2} width="32" height="18" rx="3" strokeWidth="2.5" />}
          {i === 1 && <path d={`M106 ${y + 4}h32`} strokeWidth="2" />}
          {i === 2 && <rect x="106" y={y - 2} width="32" height="18" rx="3" strokeWidth="2.5" fill={SOFT} />}
          {i === 2 && <circle cx="122" cy={y + 7} r="4" strokeWidth="2" />}
          {i > 0 && <path d={`M150 ${y + 6}h46`} strokeWidth="2.5" stroke="#9AA2C3" />}
        </g>
      ))}
    </Frame>
  );
}

/** An order list on a laptop: the dashboard, sketched. */
export function DashboardSketch(props: Props) {
  return (
    <Frame {...props} viewBox="0 0 320 220">
      <rect x="30" y="16" width="260" height="164" rx="12" fill="#fff" />
      <path d="M30 40h260" />
      <circle cx="44" cy="28" r="3" fill={INK} stroke="none" />
      <rect x="30" y="40" width="54" height="140" fill={MIST} stroke="none" />
      <path d="M42 58h30M42 74h24M42 90h28M42 106h20" strokeWidth="2.5" />
      {[0, 1, 2, 3, 4].map(i => (
        <g key={i}>
          <path d={`M96 ${62 + i * 22}h80`} strokeWidth="2.5" stroke={i ? '#9AA2C3' : INK} />
          <path d={`M190 ${62 + i * 22}h30`} strokeWidth="2.5" stroke={i ? '#9AA2C3' : INK} />
          <rect x="232" y={55 + i * 22} width="44" height="14" rx="7" fill={i % 2 ? SOFT : '#E3F3EA'} stroke="none" />
        </g>
      ))}
      <path d="M14 180h292l-14 18H28Z" fill={MIST} />
    </Frame>
  );
}
