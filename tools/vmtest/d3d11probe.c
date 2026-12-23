/* Minimal Direct3D 11 check: create a device, clear a texture, read it back.
   Prints the adapter name and "D3D11 OK" when the pixel is right.
   x86_64-w64-mingw32-gcc -O2 d3d11probe.c -o d3d11probe.exe -ld3d11 -ldxgi -luuid -static-libgcc */
#define COBJMACROS
#define INITGUID
#include <d3d11.h>
#include <dxgi.h>
#include <stdio.h>

int main(void)
{
    ID3D11Device *dev; ID3D11DeviceContext *ctx; D3D_FEATURE_LEVEL level;
    HRESULT hr = D3D11CreateDevice(NULL, D3D_DRIVER_TYPE_HARDWARE, NULL, 0, NULL, 0,
                                   D3D11_SDK_VERSION, &dev, &level, &ctx);
    if (FAILED(hr)) { printf("D3D11 device failed %08lx\n", (unsigned long)hr); return 1; }
    IDXGIDevice *dxgi; IDXGIAdapter *adapter; DXGI_ADAPTER_DESC info;
    ID3D11Device_QueryInterface(dev, &IID_IDXGIDevice, (void **)&dxgi);
    IDXGIDevice_GetAdapter(dxgi, &adapter);
    IDXGIAdapter_GetDesc(adapter, &info);
    printf("adapter: %ls  feature level: %x\n", info.Description, level);
    D3D11_TEXTURE2D_DESC d = { 256, 256, 1, 1, DXGI_FORMAT_R8G8B8A8_UNORM, { 1, 0 },
                               D3D11_USAGE_DEFAULT, D3D11_BIND_RENDER_TARGET, 0, 0 };
    ID3D11Texture2D *target, *copy; ID3D11RenderTargetView *view;
    if (FAILED(ID3D11Device_CreateTexture2D(dev, &d, NULL, &target))) return 2;
    d.Usage = D3D11_USAGE_STAGING; d.BindFlags = 0; d.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
    if (FAILED(ID3D11Device_CreateTexture2D(dev, &d, NULL, &copy))) return 3;
    if (FAILED(ID3D11Device_CreateRenderTargetView(dev, (ID3D11Resource *)target, NULL, &view))) return 4;
    const float mint[4] = { 0x69 / 255.0f, 0xEB / 255.0f, 0xC6 / 255.0f, 1.0f };
    ID3D11DeviceContext_ClearRenderTargetView(ctx, view, mint);
    ID3D11DeviceContext_CopyResource(ctx, (ID3D11Resource *)copy, (ID3D11Resource *)target);
    D3D11_MAPPED_SUBRESOURCE map;
    if (FAILED(ID3D11DeviceContext_Map(ctx, (ID3D11Resource *)copy, 0, D3D11_MAP_READ, 0, &map))) return 5;
    const unsigned char *p = (const unsigned char *)map.pData + 100 * map.RowPitch + 400;
    printf("pixel: %02x%02x%02x\n", p[0], p[1], p[2]);
    if (p[0] != 0x69 || p[1] != 0xEB || p[2] != 0xC6) return 6;
    puts("D3D11 OK");
    return 0;
}
