#ifndef LP_COLLISION_H
#define LP_COLLISION_H

#include <stddef.h>
#include <stdint.h>

#ifdef _WIN32
#define LP_EXPORT __declspec(dllexport)
#define LP_CALL __cdecl
#else
#define LP_EXPORT __attribute__((visibility("default")))
#define LP_CALL
#endif

typedef struct {
    double min_x, min_y, min_z;
    double max_x, max_y, max_z;
} LP_Box;

/* Layout entries are sizeof(struct) followed by offsetof for each field
 * in declaration order: Box, Vec3, OrientedBox, Hit, Triangle. */
#define LP_ABI_VERSION 3u
LP_EXPORT uint32_t LP_CALL lp_abi_version(void);
LP_EXPORT size_t LP_CALL lp_abi_layout(uint32_t index);

/* Caller owns all memory. Each box has finite min < max on every axis.
 * walls points to wall_count contiguous boxes, or may be NULL for zero walls.
 * Returns 1 for positive-volume intersection, 0 for clear, -1 for a missing
 * required pointer. Face, edge and corner contact are clear. No pointers retained. */
LP_EXPORT int32_t LP_CALL lp_overlaps_any(
    const LP_Box *player, const LP_Box *walls, size_t wall_count);

/* Same ownership and results. box gives the world center and unrotated extents.
 * Rotate it around its center about Y by the supplied unit cosine/sine pair.
 * Positive rotation takes local +X toward world -Z. player stays axis-aligned. */
LP_EXPORT int32_t LP_CALL lp_overlaps_yaw_box(
    const LP_Box *player, const LP_Box *box, double cosine, double sine);

typedef struct { double x, y, z; } LP_Vec3;
typedef struct { LP_Vec3 center, axis[3], half; } LP_OrientedBox;
typedef struct { double distance; LP_Vec3 normal; } LP_Hit;

/* Caller owns all pointers for the duration of the call. axis contains three independent unit edge directions.
 * A point (zero half extents) includes grazing contact. A moving AABB only
 * blocks on entering the solid. Starting inside returns distance/normal zero.
 * direction is a unit vector or zero for an overlap test, limit is in meters.
 * Returns 1 on hit, 0 on miss, -1 for a missing pointer. */
typedef struct { LP_Vec3 a, b, c; } LP_Triangle;
LP_EXPORT int32_t LP_CALL lp_cast_triangle(const LP_Vec3 *origin, const LP_Vec3 *half,
    const LP_Vec3 *direction, double limit, const LP_Triangle *target, LP_Hit *hit);

LP_EXPORT int32_t LP_CALL lp_cast_box(const LP_Vec3 *origin, const LP_Vec3 *half,
    const LP_Vec3 *direction, double limit, const LP_OrientedBox *target, LP_Hit *hit);

#endif
