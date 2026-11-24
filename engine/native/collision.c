#include "collision.h"
#include <math.h>
#include <float.h>

uint32_t LP_CALL lp_abi_version(void)
{
    return LP_ABI_VERSION;
}

size_t LP_CALL lp_abi_layout(uint32_t index)
{
    static const size_t layout[] = {
        sizeof(LP_Box),
        offsetof(LP_Box, min_x),
        offsetof(LP_Box, min_y),
        offsetof(LP_Box, min_z),
        offsetof(LP_Box, max_x),
        offsetof(LP_Box, max_y),
        offsetof(LP_Box, max_z),
        sizeof(LP_Vec3),
        offsetof(LP_Vec3, x),
        offsetof(LP_Vec3, y),
        offsetof(LP_Vec3, z),
        sizeof(LP_OrientedBox),
        offsetof(LP_OrientedBox, center),
        offsetof(LP_OrientedBox, axis),
        offsetof(LP_OrientedBox, half),
        sizeof(LP_Hit),
        offsetof(LP_Hit, distance),
        offsetof(LP_Hit, normal),
        sizeof(LP_Triangle), offsetof(LP_Triangle, a), offsetof(LP_Triangle, b), offsetof(LP_Triangle, c),
    };
    return index < sizeof(layout) / sizeof(layout[0]) ? layout[index] : SIZE_MAX;
}

int32_t LP_CALL lp_overlaps_any(const LP_Box *player, const LP_Box *walls, size_t wall_count)
{
    if (player == NULL || (wall_count > 0 && walls == NULL)) {
        return -1;
    }
    for (size_t i = 0; i < wall_count; ++i) {
        const LP_Box *wall = &walls[i];
        if (player->min_x < wall->max_x && player->max_x > wall->min_x &&
            player->min_y < wall->max_y && player->max_y > wall->min_y &&
            player->min_z < wall->max_z && player->max_z > wall->min_z) {
            return 1;
        }
    }
    return 0;
}

int32_t LP_CALL lp_overlaps_yaw_box(
    const LP_Box *player, const LP_Box *box, double cosine, double sine)
{
    if (player == NULL || box == NULL) {
        return -1;
    }
    if (player->max_y <= box->min_y || player->min_y >= box->max_y) {
        return 0;
    }

    /* Two rectangles in XZ overlap if their projections overlap on both
     * world axes and both rotated box axes (the separating axis theorem). */
    double player_x = (player->max_x - player->min_x) * 0.5;
    double player_z = (player->max_z - player->min_z) * 0.5;
    double box_x = (box->max_x - box->min_x) * 0.5;
    double box_z = (box->max_z - box->min_z) * 0.5;
    double dx = (player->min_x - box->min_x) + (player_x - box_x);
    double dz = (player->min_z - box->min_z) + (player_z - box_z);
    double c = fabs(cosine), s = fabs(sine);
    return fabs(dx) < player_x + c * box_x + s * box_z &&
           fabs(dz) < player_z + s * box_x + c * box_z &&
           fabs(dx * cosine - dz * sine) < box_x + c * player_x + s * player_z &&
           fabs(dx * sine + dz * cosine) < box_z + s * player_x + c * player_z;
}

static double dot(LP_Vec3 a, LP_Vec3 b)
{
    return a.x*b.x + a.y*b.y + a.z*b.z;
}

static LP_Vec3 cross(LP_Vec3 a, LP_Vec3 b)
{
    LP_Vec3 result = {a.y*b.z - a.z*b.y, a.z*b.x - a.x*b.z, a.x*b.y - a.y*b.x};
    return result;
}

int32_t LP_CALL lp_cast_box(const LP_Vec3 *origin, const LP_Vec3 *half,
    const LP_Vec3 *direction, double limit, const LP_OrientedBox *target, LP_Hit *hit)
{
    if (!origin || !half || !direction || !target || !hit) return -1;
    LP_Vec3 offset = {origin->x-target->center.x, origin->y-target->center.y, origin->z-target->center.z};
    LP_Vec3 axes[15] = {{1,0,0}, {0,1,0}, {0,0,1}};
    int point = half->x == 0 && half->y == 0 && half->z == 0;
    for (int i = 0; i < 3; ++i) {
        /* Face normals differ from edge directions under inherited shear. */
        axes[3+i] = cross(target->axis[(i+1)%3], target->axis[(i+2)%3]);
        for (int j = 0; j < 3; ++j) axes[6+3*i+j] = cross(axes[i], target->axis[j]);
    }
    double entry = -DBL_MAX, exit = DBL_MAX;
    LP_Vec3 normal = {0,0,0};
    /* Intersect the motion interval on every separating axis. A point needs
     * only the three target face normals. Boxes also need edge cross products. */
    for (int i = point ? 3 : 0; i < (point ? 6 : 15); ++i) {
        LP_Vec3 axis = axes[i];
        double length = sqrt(dot(axis, axis));
        if (length < 1e-12) continue;
        double radius = half->x*fabs(axis.x) + half->y*fabs(axis.y) + half->z*fabs(axis.z)
            + target->half.x*fabs(dot(axis,target->axis[0]))
            + target->half.y*fabs(dot(axis,target->axis[1]))
            + target->half.z*fabs(dot(axis,target->axis[2]));
        double center = dot(offset,axis), speed = dot(*direction,axis);
        if (speed == 0) {
            if (point ? fabs(center) > radius : fabs(center) >= radius) return 0;
            continue;
        }
        double a = (-radius-center)/speed, b = (radius-center)/speed;
        double first = fmin(a,b);
        if (first > entry) {
            double sign = (speed > 0 ? -1 : 1) / length;
            entry = first;
            normal.x = axis.x*sign; normal.y = axis.y*sign; normal.z = axis.z*sign;
        }
        exit = fmin(exit,fmax(a,b));
        if (point ? entry > exit : entry >= exit) return 0;
    }
    if (entry > limit || (point ? exit < 0 : exit <= 0)) return 0;
    hit->distance = fmax(0,entry);
    if (entry < 0) normal.x = normal.y = normal.z = 0;
    hit->normal = normal;
    return 1;
}


static LP_Vec3 difference(LP_Vec3 a, LP_Vec3 b)
{
    LP_Vec3 result = {a.x-b.x, a.y-b.y, a.z-b.z};
    return result;
}

/* Continuous separating-axis test in triangle-local coordinates. Test the
 * face first so coplanar triangles agree on the normal at shared edges. */
int32_t LP_CALL lp_cast_triangle(const LP_Vec3 *origin, const LP_Vec3 *half,
    const LP_Vec3 *direction, double limit, const LP_Triangle *target, LP_Hit *hit)
{
    if (!origin || !half || !direction || !target || !hit) return -1;
    LP_Vec3 b = difference(target->b, target->a), c = difference(target->c, target->a);
    LP_Vec3 edges[] = {b, difference(c,b), c};
    LP_Vec3 axes[13] = {{0,0,0},{1,0,0},{0,1,0},{0,0,1}};
    axes[0] = cross(b,c);
    if (dot(axes[0],axes[0]) == 0) return 0;
    for (int i=0; i<3; ++i)
        for (int j=0; j<3; ++j) axes[4+3*i+j] = cross(edges[i],axes[1+j]);
    LP_Vec3 local = difference(*origin,target->a), normal = {0,0,0};
    int point = half->x == 0 && half->y == 0 && half->z == 0;
    double entry = -DBL_MAX, exit = DBL_MAX;
    for (int i=0; i<13; ++i) {
        LP_Vec3 axis = axes[i];
        double length = sqrt(dot(axis,axis));
        if (length == 0) continue;
        double pb = i == 0 ? 0 : dot(axis,b), pc = i == 0 ? 0 : dot(axis,c);
        double r = fabs(axis.x)*half->x + fabs(axis.y)*half->y + fabs(axis.z)*half->z;
        double center = dot(axis,local), speed = dot(axis,*direction);
        double low = fmin(0,fmin(pb,pc))-r-center, high = fmax(0,fmax(pb,pc))+r-center;
        if (fabs(speed) <= length * 1e-15) {
            if (point ? low > 0 || high < 0 : low >= 0 || high <= 0) return 0;
            continue;
        }
        double a = low/speed, d = high/speed, first = fmin(a,d);
        if (first > entry) {
            double sign = (speed > 0 ? -1 : 1)/length;
            normal = (LP_Vec3){axis.x*sign,axis.y*sign,axis.z*sign};
            entry = first;
        }
        exit = fmin(exit,fmax(a,d));
        if (point ? entry > exit + 1e-12 : entry >= exit) return 0;
    }
    if (entry > limit || (point ? exit < 0 : exit <= 0)) return 0;
    hit->distance = fmax(0,entry);
    hit->normal = entry < 0 ? (LP_Vec3){0,0,0} : normal;
    return 1;
}
