import React from 'react';
import {AbsoluteFill, Audio, Img, staticFile, useCurrentFrame} from 'remotion';
import {Captions} from '../components/Caption';
import {Puppet, type Rig} from '../components/Puppet';
import {SafeZoneOverlay} from '../components/SafeZone';
import {blinkAt, bob} from '../lib/motion';
import {episode, type Timeline} from '../lib/episode';

export type StoryProps = {
  timeline: Timeline;
  background: string;
  cast: Record<string, {rig: Rig; cx: number; bottom: number; width: number}>;
};

export const Story: React.FC<StoryProps> = ({timeline, background, cast}) => {
  const frame = useCurrentFrame();
  const ep = episode(timeline);
  const captions = timeline.lines.filter(l => l.caption).map(l => ({from: l.from, to: l.to, text: l.caption}));
  return <AbsoluteFill style={{backgroundColor: '#F7F1E1'}}>
    <Img src={staticFile(background)} style={{width: '100%', height: '100%', objectFit: 'cover'}} />
    {Object.entries(cast).map(([id, c], i) => <Puppet key={id} rig={c.rig}
      cx={c.cx} bottom={c.bottom + bob(frame, 2, 54, i * 13)} width={c.width}
      blink={blinkAt(frame, 95, i * 19)} mouth={ep.mouthOf(id, frame)} />)}
    <Captions lines={captions} />
    {timeline.audio ? <Audio src={staticFile(timeline.audio)} /> : null}
    <SafeZoneOverlay />
  </AbsoluteFill>;
};
