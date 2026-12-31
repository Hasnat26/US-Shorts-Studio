import React from 'react';
import {AbsoluteFill} from 'remotion';
import type {Light} from '../lib/light';

/** Multiplies its children's colours by the scene light, leaving transparency alone. No light: no wrapper at all. */
export const Lit: React.FC<{readonly light: Light | null; readonly id: string; readonly children: React.ReactNode}> = ({light, id, children}) =>
	light ? (
		<>
			<svg width={0} height={0} style={{position: 'absolute'}}>
				<filter id={id} colorInterpolationFilters="sRGB">
					<feColorMatrix type="matrix" values={`${light[0]} 0 0 0 0  0 ${light[1]} 0 0 0  0 0 ${light[2]} 0 0  0 0 0 1 0`} />
				</filter>
			</svg>
			<AbsoluteFill style={{filter: `url(#${id})`}}>{children}</AbsoluteFill>
		</>
	) : (
		<>{children}</>
	);
