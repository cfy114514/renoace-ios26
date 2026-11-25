#include <cassert>
#include <cstdint>
#include <cstring>
#include <strings.h>

#define SWEET_SURFACE_RESULT_SIZE 0xa68
#define SWEET_SURFACE_TIMESTAMPS 0x800
struct sweet_surface_plane {
    uint32_t width, height, bytesPerRow, offset, size;
    uint16_t bytesPerElement;
    uint8_t elementWidth, elementHeight;
};
struct SweetSurface {
    uint32_t id, width, height, bytesPerRow, offset, pixelFormat, allocSize;
    uint16_t bytesPerElement;
    uint8_t elementWidth, elementHeight;
    uint32_t cacheMode, planeCount, parentID;
    sweet_surface_plane planes[20];
};
struct Map {
    uint64_t address;
    uint64_t getAddress() { return address; }
};
struct SweetSurfaceRef { Map *data, *state; };

/* ACTUAL_ENCODER */

static uint32_t read32(const uint8_t *base, unsigned offset)
{
    uint32_t value;
    memcpy(&value, base + offset, sizeof value);
    return value;
}

int main()
{
    Map data{0x123400000}, state{0x567800000};
    SweetSurfaceRef ref{&data, &state};
    SweetSurface surface{};
    surface.id = 23;
    surface.width = 732; surface.height = 133;
    surface.bytesPerRow = 2944; surface.allocSize = 507904;
    surface.bytesPerElement = 4;
    surface.elementWidth = surface.elementHeight = 1;
    surface.pixelFormat = 0x62336138;
    surface.planeCount = 2;
    surface.planes[0] = {732, 133, 2944, 0, 391552, 4, 1, 1};
    surface.planes[1] = {732, 133, 768, 393216, 102144, 1, 1, 1};
    uint8_t result[SWEET_SURFACE_RESULT_SIZE];
    memset(result, 0xa5, sizeof result);
    sweet_surface_fill_result(&surface, &ref, result);
    assert(read32(result, 0x38) == 2 && read32(result, 0x28) == 2944);
    // 20H392 copies result at Client+0x68; plane0 is Client+0xd0,
    // and GetBytesPerRowOfPlane loads Client+0xe0, hence plane+0x10.
    for (unsigned i = 0; i < 2; ++i) {
        const uint8_t *plane = result + 0x68 + 0x80 * i;
        assert(read32(plane, 0x00) == surface.planes[i].width);
        assert(read32(plane, 0x04) == surface.planes[i].height);
        assert(read32(plane, 0x0c) == surface.planes[i].offset);
        assert((read32(plane, 0x10) == surface.planes[i].bytesPerRow) &&
               "iOS16 plane pitch");
        assert(read32(plane, 0x14) == surface.planes[i].size);
        assert(plane[0x18] == surface.planes[i].bytesPerElement);
        assert(plane[0x1a] == 1 && plane[0x1b] == 1);
    }
    surface.planeCount = 0;
    surface.bytesPerRow = 4352;
    sweet_surface_fill_result(&surface, &ref, result);
    assert(read32(result, 0x38) == 0 && read32(result, 0x28) == 4352);
    for (unsigned i = 0x68; i < sizeof result; ++i) assert(result[i] == 0);
}
