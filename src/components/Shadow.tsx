import React from 'react';
import type {shadowOf} from '../lib/poseRig';

/** A watercolour contact shadow: a warm dark wash that fades to nothing, with no edge to see. */
export const Shadow: React.FC<{readonly at: NonNullable<ReturnType<typeof shadowOf>>}> = ({at}) => (
	<div
		style={{
			position: 'absolute',
			left: at.cx - at.w / 2,
			top: at.cy - at.h / 2,
			width: at.w,
			height: at.h,
			opacity: at.opacity,
			background:
				'radial-gradient(closest-side, rgba(74,56,44,0.45), rgba(74,56,44,0.3) 45%, rgba(74,56,44,0.12) 75%, rgba(74,56,44,0) 100%)',
		}}
	/>
);
