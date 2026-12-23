/* Clears a DirectX 10 picture and reads one pixel back. Exit 0 = right colour.
 *   i686-w64-mingw32-gcc -O2 d3d10probe.c -o d3d10probe.exe -ld3d10 */
#define COBJMACROS
#include <windows.h>
#include <d3d10.h>
#include <stdio.h>
int main(void) {
    ID3D10Device *dev;
    HRESULT r = D3D10CreateDevice(NULL, D3D10_DRIVER_TYPE_HARDWARE, NULL, 0, D3D10_SDK_VERSION, &dev);
    if (FAILED(r)) return printf("device %08lx\n", r), 1;
    D3D10_TEXTURE2D_DESC t = {64, 64, 1, 1, DXGI_FORMAT_R8G8B8A8_UNORM, {1, 0}, D3D10_USAGE_DEFAULT, D3D10_BIND_RENDER_TARGET, 0, 0};
    ID3D10Texture2D *target, *mem;
    ID3D10RenderTargetView *view;
    if (FAILED(ID3D10Device_CreateTexture2D(dev, &t, NULL, &target))) return 2;
    t.Usage = D3D10_USAGE_STAGING; t.BindFlags = 0; t.CPUAccessFlags = D3D10_CPU_ACCESS_READ;
    if (FAILED(ID3D10Device_CreateTexture2D(dev, &t, NULL, &mem))) return 3;
    if (FAILED(ID3D10Device_CreateRenderTargetView(dev, (ID3D10Resource *)target, NULL, &view))) return 4;
    const float colour[4] = {0x69 / 255.f, 0xEB / 255.f, 0xC6 / 255.f, 1};
    ID3D10Device_ClearRenderTargetView(dev, view, colour);
    ID3D10Device_CopyResource(dev, (ID3D10Resource *)mem, (ID3D10Resource *)target);
    D3D10_MAPPED_TEXTURE2D m;
    if (FAILED(ID3D10Texture2D_Map(mem, 0, D3D10_MAP_READ, 0, &m))) return 5;
    unsigned char *p = m.pData;
    printf("pixel: %02x%02x%02x\n", p[0], p[1], p[2]);
    return p[0] == 0x69 && p[1] == 0xEB && p[2] == 0xC6 ? (puts("D3D10 OK"), 0) : 6;
}
