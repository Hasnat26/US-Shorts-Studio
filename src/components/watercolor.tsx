import React from 'react';

/**
 * Shared watercolour-on-paper painting kit.
 * Put <WcDefs /> once inside an <svg>, then paint with <Wash>, <Blob>, <Flower>, and finish with <Paper />.
 * Meant for Stills that are rendered once to PNG: the filters are too heavy to run every video frame.
 */
export const WcDefs: React.FC<{readonly seed?: number}> = ({seed = 7}) => (
	<defs>
		<filter id="wc" x="-20%" y="-20%" width="140%" height="140%">
			<feTurbulence type="fractalNoise" baseFrequency="0.018" numOctaves={3} seed={seed} result="n" />
			<feDisplacementMap in="SourceGraphic" in2="n" scale={22} xChannelSelector="R" yChannelSelector="G" result="d" />
			<feGaussianBlur in="d" stdDeviation={1.4} result="b" />
			<feTurbulence type="fractalNoise" baseFrequency="0.007" numOctaves={3} seed={seed + 12} result="v" />
			<feColorMatrix in="v" type="matrix" values="0.32 0 0 0 0.8  0.32 0 0 0 0.8  0.32 0 0 0 0.8  0 0 0 0 1" result="vv" />
			<feComposite in="b" in2="vv" operator="arithmetic" k1={1} k2={0} k3={0} k4={0} result="m" />
			<feMorphology in="m" operator="erode" radius={3} result="er" />
			<feComposite in="m" in2="er" operator="out" result="rim" />
			<feColorMatrix in="rim" type="matrix" values="0.8 0 0 0 0  0 0.8 0 0 0  0 0 0.8 0 0  0 0 0 0.35 0" result="rimd" />
			<feMerge>
				<feMergeNode in="m" />
				<feMergeNode in="rimd" />
			</feMerge>
		</filter>
		<filter id="soft" x="-30%" y="-30%" width="160%" height="160%">
			<feTurbulence type="fractalNoise" baseFrequency="0.012" numOctaves={2} seed={seed + 4} result="n" />
			<feDisplacementMap in="SourceGraphic" in2="n" scale={40} xChannelSelector="R" yChannelSelector="G" result="d" />
			<feGaussianBlur in="d" stdDeviation={10} />
		</filter>
		<filter id="paper" x="0" y="0" width="100%" height="100%">
			<feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves={2} seed={5} result="p" />
			<feColorMatrix in="p" type="matrix" values="0 0 0 0 0.45  0 0 0 0 0.38  0 0 0 0 0.3  0 0 0 0.05 0" />
		</filter>
	</defs>
);

type PathProps = React.SVGProps<SVGPathElement> & {readonly fill: string};
/** A painted shape with wobbly, pooled, rimmed edges. */
export const Wash: React.FC<PathProps> = (p) => <path filter="url(#wc)" {...p} />;

/** A painted round/oval dab. */
export const Blob: React.FC<{
	readonly cx: number;
	readonly cy: number;
	readonly r: number;
	readonly ry?: number;
	readonly fill: string;
	readonly opacity?: number;
	readonly rotate?: number;
	readonly soft?: boolean;
}> = ({cx, cy, r, ry, fill, opacity = 0.9, rotate = 0, soft = false}) => (
	<ellipse
		cx={cx}
		cy={cy}
		rx={r}
		ry={ry ?? r}
		fill={fill}
		opacity={opacity}
		transform={rotate ? `rotate(${rotate} ${cx} ${cy})` : undefined}
		filter={soft ? 'url(#soft)' : 'url(#wc)'}
	/>
);

export const Flower: React.FC<{readonly x: number; readonly y: number; readonly color: string; readonly size?: number}> = ({
	x,
	y,
	color,
	size = 1,
}) => (
	<g transform={`translate(${x} ${y}) scale(${size})`} filter="url(#wc)">
		{[0, 72, 144, 216, 288].map((a) => (
			<ellipse key={a} cx={0} cy={-13} rx={9} ry={13} fill={color} transform={`rotate(${a})`} />
		))}
		<circle r={7} fill="#F6C453" />
	</g>
);

/** Fine paper grain on top of everything. */
export const Paper: React.FC<{readonly w?: number; readonly h?: number}> = ({w = 1080, h = 1920}) => (
	<rect width={w} height={h} filter="url(#paper)" />
);

/** Soft white cloud. */
export const Cloud: React.FC<{readonly x: number; readonly y: number; readonly s?: number; readonly color?: string; readonly opacity?: number}> = ({
	x,
	y,
	s = 1,
	color = '#FFFFFF',
	opacity = 0.85,
}) => (
	<g transform={`translate(${x} ${y}) scale(${s})`} opacity={opacity} filter="url(#soft)">
		<ellipse rx={130} ry={42} fill={color} />
		<ellipse cx={-50} cy={-26} rx={70} ry={45} fill={color} />
		<ellipse cx={45} cy={-34} rx={80} ry={52} fill={color} />
	</g>
);
