import React from 'react';
import {AbsoluteFill, Audio, staticFile, useCurrentFrame} from 'remotion';
import {Backdrop, scenesOf} from '../components/Backdrop';
import {Captions} from '../components/Caption';
import {PosePuppet} from '../components/PosePuppet';
import {Puppet, type Rig} from '../components/Puppet';
import {SAFE, SafeZoneOverlay} from '../components/SafeZone';
import {cameraAt, pulse, shake, type CameraKey} from '../lib/camera';
import {blinkAt, bob} from '../lib/motion';
import {episode, type Timeline} from '../lib/episode';
import {flapFrame, poseAt, type MouthShape, type PoseRig} from '../lib/poseRig';

type CastEntry = {
  rig: Rig | PoseRig; cx: number; bottom: number; width: number;
  /** between its own lines the character shows its default pose (e.g. a bird that hovers and flaps) */
  idle_default?: boolean;
  /** flap frames per second, overriding the rig's flap_fps */
  flap_fps?: number;
};

export type StoryProps = {
  timeline: Timeline;
  /** public path of the background; lines may switch to another (line.bg, set by studio.py) */
  background: string;
  cast: Record<string, CastEntry>;
  /** a quick push-in on the speaker at every line (default on) */
  camera?: boolean;
  /** slow drift on the background painting (default on) */
  backgroundMotion?: boolean;
};

const isPoseRig = (r: Rig | PoseRig): r is PoseRig => (r as PoseRig).kind === 'poses';

/** Rough scene point of a character's face, for the camera to frame. */
const facePoint = (c: CastEntry) => {
  if (!isPoseRig(c.rig)) return {x: c.cx, y: c.bottom - c.width * 0.8};
  const base = c.rig.poses[c.rig.default_pose];
  const k = c.width / base.w;
  return {x: c.cx + (base.face[0] - base.w / 2) * k, y: c.bottom - (base.h - base.face[1]) * k};
};

const ZOOMS = [1.0, 1.05, 1.025];
const MOVE = 9; // frames for each push

/**
 * One camera framing per line: wide, close, medium in turn. Each zoom grows about a point on the
 * bottom safe line, between the speaker and the middle of the cast, so feet never drop into the
 * Shorts UI and nobody is pushed past the right safe edge.
 */
const lineCamera = (timeline: Timeline, cast: Record<string, CastEntry>): CameraKey[] => {
  const keys: CameraKey[] = [[0, 1, 540, 960]];
  let prev: CameraKey = keys[0];
  timeline.lines.forEach((l, i) => {
    const c = cast[l.speaker];
    if (!c || l.from <= prev[0]) return;
    const z = ZOOMS[i % ZOOMS.length];
    const f = facePoint(c);
    const px = Math.min(700, Math.max(500, f.x));
    const next: CameraKey = [l.from + MOVE, z, px + (540 - px) / z, SAFE.bottom + (960 - SAFE.bottom) / z];
    keys.push([l.from, prev[1], prev[2], prev[3]], next);
    prev = next;
  });
  return keys;
};

export const Story: React.FC<StoryProps> = ({timeline, background, cast, camera = true, backgroundMotion = true}) => {
  const frame = useCurrentFrame();
  const ep = episode(timeline);
  const captions = timeline.lines.filter(l => l.caption).map(l => ({from: l.from, to: l.to, text: l.caption}));
  // a pose change can ask for a little camera shake (rig.json: "shake": true)
  let jolt = 0;
  const actors = Object.entries(cast).map(([id, c], i) => {
    // a perched character stays put on its branch
    const y = c.bottom + (isPoseRig(c.rig) && c.rig.perch ? 0 : bob(frame, 2, 54, i * 13));
    if (!isPoseRig(c.rig)) {
      return <Puppet key={id} rig={c.rig} cx={c.cx} bottom={y} width={c.width}
        blink={blinkAt(frame, 95, i * 19)} mouth={ep.mouthOf(id, frame)} />;
    }
    const line = timeline.lines.find(l => l.speaker === id && frame >= l.from && frame < l.to);
    const held = poseAt(timeline.lines, id, frame, c.rig.default_pose);
    const idle = c.idle_default && !line;
    const pose = idle ? c.rig.default_pose : held.pose;
    const since = idle ? -1 : held.since;
    if (since >= 0 && c.rig.poses[pose]?.shake) jolt += shake(frame, since, 14, 9);
    const mouth = line ? ((line.vis?.[frame - line.from] ?? 'rest') as MouthShape) : null;
    // wings flap only while the character listens; on its own lines it holds the still pose and talks
    const shown = line ? pose : flapFrame(c.rig, pose, frame, timeline.fps || 30, c.flap_fps);
    return <PosePuppet key={id} rig={c.rig} pose={pose} frame={shown}
      cx={c.cx} bottom={y} width={c.width}
      mouth={mouth} blink={blinkAt(frame, 95, i * 19) > 0.5}
      squash={since >= 0 ? pulse(frame, since, -0.06, 8) : 1} />;
  });
  const cam = camera ? cameraAt(frame, lineCamera(timeline, cast)) : null;
  const moves = [jolt ? `translate(${jolt}px, ${jolt * 0.6}px)` : '', cam ? cam.transform : ''].join(' ').trim();
  return <AbsoluteFill style={{backgroundColor: '#F7F1E1'}}>
    <AbsoluteFill style={moves ? {transformOrigin: '0 0', transform: moves} : undefined}>
      <Backdrop scenes={scenesOf(timeline.lines, background)} frame={frame} motion={backgroundMotion} />
      {actors}
    </AbsoluteFill>
    <Captions lines={captions} />
    {timeline.audio ? <Audio src={staticFile(timeline.audio)} /> : null}
    <SafeZoneOverlay />
  </AbsoluteFill>;
};
