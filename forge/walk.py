"""Roblox R15-scale first-person walkthrough physics and stair-climbing controller."""

from __future__ import annotations

from dataclasses import dataclass
from math import atan2, cos, degrees, radians, sin, sqrt

import numpy as np

from .geometry import part_bounds, rotations

# Roblox R15 human-scale dimensions in studs.
EYE_HEIGHT = 4.6
AVATAR_HEIGHT = 5.5
AVATAR_RADIUS = 1.05
STEP_HEIGHT = 1.45
WALK_SPEED = 16.0  # Roblox default Humanoid.WalkSpeed
SPRINT_SPEED = 30.0
FLY_SPEED = 28.0
GRAVITY = 64.0
JUMP_SPEED = 24.0


@dataclass(frozen=True)
class WalkCollider:
    """World-space solid or sloped wedge ramp used by R15 walkthrough physics."""

    min_x: float
    min_y: float
    min_z: float
    max_x: float
    max_y: float
    max_z: float
    shape: str = "Block"
    center: tuple[float, float, float] = (0.0, 0.0, 0.0)
    size: tuple[float, float, float] = (1.0, 1.0, 1.0)
    inv_rot: np.ndarray | None = None

    def surface_y(self, x: float, z: float, radius: float) -> float | None:
        """Return walkable top surface Y under (x, z), or None if outside footprint."""
        if (
            x + radius <= self.min_x
            or x - radius >= self.max_x
            or z + radius <= self.min_z
            or z - radius >= self.max_z
        ):
            return None
        if self.shape == "Wedge" and self.inv_rot is not None:
            dx = x - self.center[0]
            dz = z - self.center[2]
            # Local XZ in the wedge's horizontal frame.
            lx = self.inv_rot[0, 0] * dx + self.inv_rot[0, 2] * dz
            lz = self.inv_rot[2, 0] * dx + self.inv_rot[2, 2] * dz
            hx = self.size[0] * 0.5
            hz = self.size[2] * 0.5
            if abs(lx) > hx + radius or abs(lz) > hz + radius:
                return None
            if self.size[2] <= 1e-6:
                return self.max_y
            t = max(0.0, min(1.0, (lz + hz) / self.size[2]))
            return self.center[1] - self.size[1] * 0.5 + t * self.size[1]
        return self.max_y


def build_colliders(scene) -> list[WalkCollider]:
    """Build walkthrough colliders from compiled collision hulls (or legacy parts)."""
    sources = []
    if getattr(scene, "collisions", None):
        for col in scene.collisions:
            sources.append(col.preview())
    else:
        for part in getattr(scene, "parts", ()):
            # Skip non-solid foliage sprays, water, and invisible markers.
            if part.transparency >= 0.99:
                continue
            if part.material == "LeafyGrass":
                continue
            sources.append(part)
    if not sources:
        return []
    lo, hi = part_bounds(sources)
    rots = rotations([p.rotation for p in sources])
    result = []
    for i, part in enumerate(sources):
        shape = "Wedge" if part.shape == "Wedge" else "Block"
        inv_rot = rots[i].T if shape == "Wedge" else None
        result.append(
            WalkCollider(
                float(lo[i, 0]),
                float(lo[i, 1]),
                float(lo[i, 2]),
                float(hi[i, 0]),
                float(hi[i, 1]),
                float(hi[i, 2]),
                shape=shape,
                center=tuple(float(v) for v in part.position),
                size=tuple(float(v) for v in part.size),
                inv_rot=inv_rot,
            )
        )
    return result


def spawn_position(scene, colliders: list[WalkCollider]) -> tuple[np.ndarray, float]:
    """Place the R15 walker at street level facing the primary entrance."""
    parts = getattr(scene, "parts", ())
    if not parts:
        return np.array([0.0, 0.0, 12.0], dtype="f8"), 0.0
    lo, hi = part_bounds(parts)
    low, high = lo.min(axis=0), hi.max(axis=0)
    center = (low + high) * 0.5
    ground_y = max(0.0, float(low[1]))

    # Prefer spawning directly outside an exterior doorway when a SceneGraph exists.
    graph = getattr(scene, "graph", None)
    if graph is not None:
        from .ir import Story

        best = None
        for node in graph.nodes():
            if not isinstance(node, Story) or node.y > ground_y + 4.0:
                continue
            for opening in node.metadata.get("openings", ()):
                if opening.get("kind") not in ("DoorOpening", "ArchOpening"):
                    continue
                if opening.get("sill", 0) > 0.5:
                    continue
                pos = opening.get("position")
                if not pos:
                    continue
                # Pick the southernmost (front-most +Z) street-level door.
                if best is None or pos[2] > best[2]:
                    best = (float(pos[0]), float(node.y), float(pos[2]))
        if best is not None:
            dx = best[0] - center[0]
            dz = best[2] - center[2]
            norm = sqrt(dx * dx + dz * dz)
            if norm > 1e-4:
                ox, oz = dx / norm, dz / norm
            else:
                ox, oz = 0.0, 1.0
            sx = best[0] + ox * 9.0
            sz = best[2] + oz * 9.0
            yaw = degrees(atan2(ox, oz))
            foot_y = _sample_ground(colliders, sx, sz, best[1])
            return np.array([sx, foot_y, sz], dtype="f8"), yaw

    # Fallback: stand on the front apron (+Z) looking toward the building center.
    sx = float(center[0])
    sz = float(high[2]) + 10.0
    foot_y = _sample_ground(colliders, sx, sz, ground_y)
    return np.array([sx, foot_y, sz], dtype="f8"), 0.0


def _sample_ground(
    colliders: list[WalkCollider], x: float, z: float, hint_y: float
) -> float:
    best = 0.0
    for col in colliders:
        top = col.surface_y(x, z, AVATAR_RADIUS * 0.6)
        if top is not None and top <= hint_y + 2.5 and top > best:
            best = top
    return best


class WalkController:
    """Interactive R15 character controller with gravity, jumping, stairs, and fly mode."""

    def __init__(self):
        self.colliders: list[WalkCollider] = []
        self.floor_elevations: tuple[float, ...] = ()
        self.spawn_pos = np.array([0.0, 0.0, 12.0], dtype="f8")
        self.spawn_yaw = 0.0
        self.position = self.spawn_pos.copy()  # Foot position (X, Y, Z) in studs
        self.velocity_y = 0.0
        self.yaw = 0.0  # Degrees: 0 faces -Z, +90 faces -X (matches geometry.basis)
        self.pitch = 0.0  # Degrees: positive looks UP, clamped to [-82, 82]
        self.grounded = True
        self.noclip = False

    def load_scene(self, scene, *, reset: bool = True) -> None:
        self.colliders = build_colliders(scene)
        self.floor_elevations = tuple(getattr(scene, "floor_elevations", ()))
        self.spawn_pos, self.spawn_yaw = spawn_position(scene, self.colliders)
        if reset:
            self.reset()

    def reset(self) -> None:
        self.position = self.spawn_pos.copy()
        self.yaw = self.spawn_yaw
        self.pitch = 0.0
        self.velocity_y = 0.0
        self.grounded = True

    @property
    def eye(self) -> np.ndarray:
        return self.position + np.array([0.0, EYE_HEIGHT, 0.0], dtype="f8")

    @property
    def floor_label(self) -> str:
        y = float(self.position[1])
        if not self.floor_elevations:
            return f"Y {y:.1f} st"
        floor_idx = 1
        for i, elev in enumerate(sorted(self.floor_elevations), start=1):
            if y >= elev - 1.5:
                floor_idx = i
        return f"Floor {floor_idx} · Y {y:.1f} st"

    def look(self, dyaw: float, dpitch: float) -> None:
        self.yaw = (self.yaw + dyaw) % 360.0
        self.pitch = max(-82.0, min(82.0, self.pitch + dpitch))

    def jump(self) -> None:
        if not self.noclip and self.grounded:
            self.velocity_y = JUMP_SPEED
            self.grounded = False

    def toggle_noclip(self) -> bool:
        self.noclip = not self.noclip
        self.velocity_y = 0.0
        return self.noclip

    def _horizontal_blocked(self, x: float, y: float, z: float) -> float | None:
        """Return required step-up Y if passable, None if clear, or inf if blocked."""
        foot_min = y + 0.08
        head_max = y + AVATAR_HEIGHT - 0.05
        step_target = None
        for col in self.colliders:
            if (
                x + AVATAR_RADIUS <= col.min_x
                or x - AVATAR_RADIUS >= col.max_x
                or z + AVATAR_RADIUS <= col.min_z
                or z - AVATAR_RADIUS >= col.max_z
            ):
                continue
            if col.shape == "Wedge":
                top = col.surface_y(x, z, AVATAR_RADIUS)
                if top is None or top <= foot_min or col.min_y >= head_max:
                    continue
                if top <= y + STEP_HEIGHT:
                    step_target = max(step_target or top, top)
                    continue
                return float("inf")
            if col.max_y <= foot_min or col.min_y >= head_max:
                continue
            if col.max_y <= y + STEP_HEIGHT:
                step_target = max(step_target or col.max_y, col.max_y)
            else:
                return float("inf")
        if step_target is not None and self._headroom_blocked(x, step_target, z):
            # Ensure stepping up has enough headroom for an R15 avatar.
            return float("inf")
        return step_target

    def _headroom_blocked(self, x: float, foot_y: float, z: float) -> bool:
        low_y = foot_y + 0.1
        high_y = foot_y + AVATAR_HEIGHT - 0.05
        for col in self.colliders:
            if (
                x + AVATAR_RADIUS <= col.min_x
                or x - AVATAR_RADIUS >= col.max_x
                or z + AVATAR_RADIUS <= col.min_z
                or z - AVATAR_RADIUS >= col.max_z
            ):
                continue
            if col.shape == "Wedge":
                top = col.surface_y(x, z, AVATAR_RADIUS)
                if top is None or top <= low_y or col.min_y >= high_y:
                    continue
                return True
            if col.max_y > low_y and col.min_y < high_y:
                return True
        return False

    def _supporting_floor(self, x: float, foot_y: float, z: float) -> float:
        support = 0.0
        max_reach = foot_y + (STEP_HEIGHT if self.grounded else 0.25)
        for col in self.colliders:
            top = col.surface_y(x, z, AVATAR_RADIUS * 0.85)
            if top is not None and top <= max_reach and top > support:
                support = top
        return support

    def step(
        self,
        dt: float,
        *,
        forward: float = 0.0,
        strafe: float = 0.0,
        vertical: float = 0.0,
        sprint: bool = False,
    ) -> bool:
        """Advance physics by dt seconds. Returns True if pose changed."""
        dt = max(0.0, min(float(dt), 0.05))
        if dt <= 0.0:
            return False
        before = (float(self.position[0]), float(self.position[1]), float(self.position[2]))
        a = radians(self.yaw)
        b = radians(self.pitch)

        if self.noclip:
            speed = (FLY_SPEED * 1.8) if sprint else FLY_SPEED
            fwd = np.array([-sin(a) * cos(b), sin(b), -cos(a) * cos(b)], dtype="f8")
            right = np.array([cos(a), 0.0, -sin(a)], dtype="f8")
            move = fwd * forward + right * strafe + np.array([0.0, vertical, 0.0])
            mag = float(np.linalg.norm(move))
            if mag > 1e-6:
                self.position += (move / max(1.0, mag)) * speed * dt
                self.position[1] = max(-2.0, float(self.position[1]))
            after = (
                float(self.position[0]),
                float(self.position[1]),
                float(self.position[2]),
            )
            return after != before

        speed = SPRINT_SPEED if sprint else WALK_SPEED
        fwd_xz = np.array([-sin(a), -cos(a)], dtype="f8")
        right_xz = np.array([cos(a), -sin(a)], dtype="f8")
        wish = fwd_xz * forward + right_xz * strafe
        mag = float(np.linalg.norm(wish))
        if mag > 1e-6:
            wish = (wish / max(1.0, mag)) * speed * dt
        else:
            wish = np.zeros(2, dtype="f8")

        x, y, z = float(self.position[0]), float(self.position[1]), float(self.position[2])

        # Sub-step horizontal motion so fast sprints never tunnel through thin walls.
        steps = max(1, int(mag * speed * dt / 0.45) + 1) if mag > 1e-6 else 1
        dx, dz = float(wish[0]) / steps, float(wish[1]) / steps
        for _ in range(steps):
            if abs(dx) > 1e-8:
                res = self._horizontal_blocked(x + dx, y, z)
                if res is None:
                    x += dx
                elif res < float("inf"):
                    x += dx
                    y = max(y, res)
            if abs(dz) > 1e-8:
                res = self._horizontal_blocked(x, y, z + dz)
                if res is None:
                    z += dz
                elif res < float("inf"):
                    z += dz
                    y = max(y, res)

        # Vertical gravity / floor support / ceiling clamp.
        support = self._supporting_floor(x, y, z)
        if self.grounded and self.velocity_y <= 0.0:
            if y - support <= STEP_HEIGHT:
                y = support
                self.velocity_y = 0.0
            else:
                self.grounded = False
        if not self.grounded:
            self.velocity_y -= GRAVITY * dt
            next_y = y + self.velocity_y * dt
            if self.velocity_y > 0.0 and self._headroom_blocked(x, next_y, z):
                self.velocity_y = 0.0
            elif next_y <= support:
                y = support
                self.velocity_y = 0.0
                self.grounded = True
            else:
                y = next_y
        else:
            y = max(y, support)

        self.position[:] = (x, y, z)
        after = (x, y, z)
        return after != before
