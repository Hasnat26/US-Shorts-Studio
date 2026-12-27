import React from 'react';
import {Composition, Folder, Still} from 'remotion';
import {DemoBackground, PlaceholderArt, StarArt, WORLD_H} from './demo/Art';
import {DEMO_FRAMES, Demo} from './demo/Demo';
import {Story, type StoryProps} from './studio/Story';
import {layoutOf} from './lib/layout';
import {RIGS} from './demo/Art';
import demoTimeline from './demo/timeline.json';
import type {Timeline} from './lib/episode';

const storyDefaults: StoryProps = {timeline: demoTimeline as Timeline, background: 'demo/bg.png', cast: {
  blob: {rig: RIGS.blob, cx: 300, bottom: 1450, width: 250},
  bean: {rig: RIGS.bean, cx: 650, bottom: 1450, width: 250},
}};

export const RemotionRoot: React.FC = () => (
	<>
		<Folder name="Demo">
			<Composition id="Demo" component={Demo} durationInFrames={DEMO_FRAMES} fps={30} width={1080} height={1920} />
		</Folder>
		<Folder name="Studio">
      <Composition id="Story" component={Story} defaultProps={storyDefaults} durationInFrames={DEMO_FRAMES} fps={30} width={1080} height={1920} calculateMetadata={({props}) => ({durationInFrames: props.timeline.durationInFrames, width: layoutOf(props.format).width, height: layoutOf(props.format).height})} />
    </Folder>
    <Folder name="Art">
			<Still id="DemoBackground" component={DemoBackground} width={1080} height={WORLD_H} />
			<Still id="BlobArt" component={PlaceholderArt} defaultProps={{id: 'blob' as const}} width={400} height={520} />
			<Still id="BeanArt" component={PlaceholderArt} defaultProps={{id: 'bean' as const}} width={400} height={520} />
			<Still id="StarArt" component={StarArt} width={200} height={200} />
		</Folder>
	</>
);
