import React from 'react';
import {Composition, Folder, Still} from 'remotion';
import {DemoBackground, PlaceholderArt, StarArt, WORLD_H} from './demo/Art';
import {DEMO_FRAMES, Demo} from './demo/Demo';

export const RemotionRoot: React.FC = () => (
	<>
		<Folder name="Demo">
			<Composition id="Demo" component={Demo} durationInFrames={DEMO_FRAMES} fps={30} width={1080} height={1920} />
		</Folder>
		<Folder name="Art">
			<Still id="DemoBackground" component={DemoBackground} width={1080} height={WORLD_H} />
			<Still id="BlobArt" component={PlaceholderArt} defaultProps={{id: 'blob' as const}} width={400} height={520} />
			<Still id="BeanArt" component={PlaceholderArt} defaultProps={{id: 'bean' as const}} width={400} height={520} />
			<Still id="StarArt" component={StarArt} width={200} height={200} />
		</Folder>
	</>
);
