import React from 'react';
import {AbsoluteFill} from 'remotion';

/** Recolours its children with the scene light (see colorMatrix), leaving transparency alone. Null: no wrapper at all. */
export const Lit: React.FC<{readonly matrix: string | null; readonly id: string; readonly children: React.ReactNode}> = ({matrix, id, children}) =>
	matrix ? (
		<>
			<svg width={0} height={0} style={{position: 'absolute'}}>
				<filter id={id} colorInterpolationFilters="sRGB">
					<feColorMatrix type="matrix" values={matrix} />
				</filter>
			</svg>
			<AbsoluteFill style={{filter: `url(#${id})`}}>{children}</AbsoluteFill>
		</>
	) : (
		<>{children}</>
	);
