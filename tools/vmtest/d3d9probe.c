/* Clears a DirectX 9 picture and reads one pixel back. Exit 0 = right colour.
 *   i686-w64-mingw32-gcc -O2 d3d9probe.c -o d3d9probe.exe -ld3d9 */
#define COBJMACROS
#include <windows.h>
#include <d3d9.h>
#include <stdio.h>
int main(void) {
    HWND w = CreateWindowA("STATIC", "d3d9", WS_OVERLAPPEDWINDOW, 0, 0, 256, 256, 0, 0, 0, 0);
    IDirect3D9 *d = Direct3DCreate9(D3D_SDK_VERSION);
    if (!d) return puts("no Direct3D 9"), 1;
    D3DADAPTER_IDENTIFIER9 id;
    IDirect3D9_GetAdapterIdentifier(d, 0, 0, &id);
    printf("adapter: %s\n", id.Description);
    D3DPRESENT_PARAMETERS p = {0};
    p.Windowed = TRUE; p.SwapEffect = D3DSWAPEFFECT_DISCARD; p.hDeviceWindow = w;
    p.BackBufferFormat = D3DFMT_X8R8G8B8; p.BackBufferWidth = p.BackBufferHeight = 64;
    IDirect3DDevice9 *dev;
    HRESULT r = IDirect3D9_CreateDevice(d, 0, D3DDEVTYPE_HAL, w, D3DCREATE_HARDWARE_VERTEXPROCESSING, &p, &dev);
    if (FAILED(r)) return printf("device %08lx\n", r), 2;
    IDirect3DSurface9 *back, *mem;
    IDirect3DDevice9_Clear(dev, 0, 0, D3DCLEAR_TARGET, 0xFF69EBC6, 1, 0);
    IDirect3DDevice9_GetRenderTarget(dev, 0, &back);
    r = IDirect3DDevice9_CreateOffscreenPlainSurface(dev, 64, 64, D3DFMT_X8R8G8B8, D3DPOOL_SYSTEMMEM, &mem, 0);
    if (FAILED(r) || FAILED(r = IDirect3DDevice9_GetRenderTargetData(dev, back, mem))) return printf("copy %08lx\n", r), 3;
    D3DLOCKED_RECT l;
    if (FAILED(r = IDirect3DSurface9_LockRect(mem, &l, 0, D3DLOCK_READONLY))) return printf("lock %08lx\n", r), 4;
    DWORD pixel = *(DWORD *)l.pBits & 0xFFFFFF;
    printf("pixel: %06lx\n", pixel);
    return pixel == 0x69EBC6 ? (puts("D3D9 OK"), 0) : 5;
}
