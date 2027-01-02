import React from 'react';
import {AbsoluteFill, Audio, staticFile, useCurrentFrame} from 'remotion';
import {Backdrop, sceneLight, scenesOf, Thrown} from '../components/Backdrop';
import {Lit} from '../components/Lit';
import {captionBox, Captions} from '../components/Caption';
import {captionParts} from '../lib/readAlong';
import {PosePuppet} from '../components/PosePuppet';
import {Puppet, type Rig} from '../components/Puppet';
import {SafeZoneOverlay} from '../components/SafeZone';
import {cameraAt, pulse, shake} from '../lib/camera';
import {layoutOf, lineCamera, onScreen, type Format} from '../lib/layout';
import {bob} from '../lib/motion';
import {blinkSeeded} from '../lib/blink';
import {episode, type Timeline} from '../lib/episode';
import {Shadow} from '../components/Shadow';
import {flapFrame, groundOf, hopAt, idleMotion, moveAt, nodAt, poseShown, posePlace, shadowLine, shadowOf, flippedAt, mirrorX, heldAt, swingAt, type MouthShape, type PoseRig} from '../lib/poseRig';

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
  /** frame size (default a 9x16 Short); studio.py sets it from the channel profile */
  format?: Format;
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

export const Story: React.FC<StoryProps> = ({timeline, background, cast, camera = true, backgroundMotion = true, format}) => {
  const frame = useCurrentFrame();
  const ep = episode(timeline);
  const layout = layoutOf(format);
  const on = onScreen(timeline.lines, frame, Object.keys(cast));
  // the screen shows what is said; a line's caption only marks its key words
  const captions = timeline.lines.filter(l => !l.speaker.startsWith('sfx:'))
    .flatMap(l => captionParts(l, timeline.fps || 30, captionBox(layout)));
  // a pose change can ask for a little camera shake (rig.json: "shake": true)
  let jolt = 0;
  const ground = groundOf(Object.values(cast), layout.pivotY);
  const shadows: React.ReactNode[] = []; // drawn under everyone, so no shadow falls across a neighbour
  const actors = Object.entries(cast).map(([id, c], i) => {
    if (!on.includes(id)) return null; // i stays the cast position, so bob and blink keep their timing
    const sway = bob(frame, 2, 54, i * 13);
    if (!isPoseRig(c.rig)) {
      return <Puppet key={id} rig={c.rig} cx={c.cx} bottom={c.bottom + sway} width={c.width}
        blink={blinkSeeded(frame, i + 1, timeline.fps || 30)} mouth={ep.mouthOf(id, frame)} />;
    }
    const line = timeline.lines.find(l => l.speaker === id && frame >= l.from && frame < l.to);
    const {pose, since} = poseShown(timeline.lines, id, frame, c.rig, c.idle_default);
    if (since >= 0 && c.rig.poses[pose]?.shake) jolt += shake(frame, since, 14, 9);
    const mouth = line ? ((line.vis?.[frame - line.from] ?? 'rest') as MouthShape) : null;
    // wings flap only while the character listens; on its own lines it holds the still pose and talks
    const shown = line ? pose : flapFrame(c.rig, pose, frame, timeline.fps || 30, c.flap_fps);
    const {dy, stretch} = idleMotion(c.rig, sway);
    const y = c.bottom + dy;
    const air = hopAt(frame - since);
    const place = posePlace(c.rig, pose, c.cx, y, c.width, air);
    // before the first line everyone is already turned as on it, so nobody mirror-flips as the video starts
    const flip = flippedAt(timeline.lines, Math.max(frame, timeline.lines[0]?.from ?? 0), id, cast, c.rig.poses[pose]?.faces);
    const shade = shadowOf(c.rig, place, shadowLine(c.rig, c.bottom, ground), flip ? mirrorX(c.rig, place) : undefined);
    if (shade) shadows.push(<Shadow key={id} at={shade} />);
    return <PosePuppet key={id} rig={c.rig} pose={pose} frame={shown}
      cx={c.cx} bottom={y} width={c.width} air={air}
      swing={line ? swingAt(frame - line.from, line.to - line.from, timeline.fps || 30) : 0}
      flip={flip} nod={nodAt(timeline.lines, frame, id, cast, timeline.fps || 30)}
      mouth={mouth} blink={blinkSeeded(frame, i + 1, timeline.fps || 30) > 0.5}
      // the settle of a move takes the place of the old pop at a pose change
      squash={(moveAt(timeline.lines, frame, id, cast, timeline.fps || 30) ?? (since >= 0 ? pulse(frame, since, -0.06, 8) : 1)) * stretch} />;
  });
  const size = {w: layout.width, h: layout.height};
  const keys = lineCamera(timeline.lines, who => (cast[who] ? facePoint(cast[who]).x : undefined), layout);
  const cam = camera ? cameraAt(frame, keys, size, {x: 0, y: 0}, size) : null;
  const scenes = scenesOf(timeline.lines, background);
  const moves = [jolt ? `translate(${jolt}px, ${jolt * 0.6}px)` : '', cam ? cam.transform : ''].join(' ').trim();
  return <AbsoluteFill style={{backgroundColor: '#F7F1E1'}}>
    <AbsoluteFill style={moves ? {transformOrigin: '0 0', transform: moves} : undefined}>
      <Backdrop scenes={scenes} frame={frame} motion={backgroundMotion} layout={layout}
        held={heldAt(timeline.lines, frame, cast, on)} />
      <Lit matrix={sceneLight(scenes, frame)} id="actor-light">
        {shadows}
        {actors}
        <Thrown scenes={scenes} frame={frame} layout={layout} />
      </Lit>
    </AbsoluteFill>
    <Captions lines={captions} layout={layout} />
    {timeline.audio ? <Audio src={staticFile(timeline.audio)} /> : null}
    {layout.width < layout.height ? <SafeZoneOverlay /> : null}
  </AbsoluteFill>;
};
