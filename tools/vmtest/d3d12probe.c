/* Minimal Direct3D 12 check: create a device, clear a render target, read it back.
   Prints "D3D12 OK" when the pixel is right.
   x86_64-w64-mingw32-gcc -O2 d3d12probe.c -o d3d12probe.exe -ld3d12 -ldxgi -luuid -static-libgcc */
#define COBJMACROS
#define INITGUID
#define WIDL_C_INLINE_WRAPPERS
#include <d3d12.h>
#include <stdio.h>

#define TRY(call) do { HRESULT hr = (call); if (FAILED(hr)) { \
    printf("line %d failed %08lx\n", __LINE__, (unsigned long)hr); return 1; } } while (0)

int main(void)
{
    ID3D12Device *dev; ID3D12CommandQueue *queue; ID3D12CommandAllocator *alloc;
    ID3D12GraphicsCommandList *list; ID3D12DescriptorHeap *heap; ID3D12Resource *target, *copy; ID3D12Fence *fence;
    TRY(D3D12CreateDevice(NULL, D3D_FEATURE_LEVEL_11_0, &IID_ID3D12Device, (void **)&dev));
    D3D12_COMMAND_QUEUE_DESC q = { D3D12_COMMAND_LIST_TYPE_DIRECT, 0, 0, 0 };
    TRY(ID3D12Device_CreateCommandQueue(dev, &q, &IID_ID3D12CommandQueue, (void **)&queue));
    TRY(ID3D12Device_CreateCommandAllocator(dev, q.Type, &IID_ID3D12CommandAllocator, (void **)&alloc));
    TRY(ID3D12Device_CreateCommandList(dev, 0, q.Type, alloc, NULL, &IID_ID3D12GraphicsCommandList, (void **)&list));
    D3D12_DESCRIPTOR_HEAP_DESC h = { D3D12_DESCRIPTOR_HEAP_TYPE_RTV, 1, 0, 0 };
    TRY(ID3D12Device_CreateDescriptorHeap(dev, &h, &IID_ID3D12DescriptorHeap, (void **)&heap));
    const float mint[4] = { 0x69 / 255.0f, 0xEB / 255.0f, 0xC6 / 255.0f, 1.0f };
    D3D12_RESOURCE_DESC d = { D3D12_RESOURCE_DIMENSION_TEXTURE2D, 0, 64, 64, 1, 1, DXGI_FORMAT_R8G8B8A8_UNORM,
                              { 1, 0 }, D3D12_TEXTURE_LAYOUT_UNKNOWN, D3D12_RESOURCE_FLAG_ALLOW_RENDER_TARGET };
    D3D12_CLEAR_VALUE clear = { .Format = d.Format, .Color = { mint[0], mint[1], mint[2], mint[3] } };
    D3D12_HEAP_PROPERTIES gpu = { D3D12_HEAP_TYPE_DEFAULT, 0, 0, 1, 1 }, cpu = { D3D12_HEAP_TYPE_READBACK, 0, 0, 1, 1 };
    TRY(ID3D12Device_CreateCommittedResource(dev, &gpu, 0, &d, D3D12_RESOURCE_STATE_RENDER_TARGET, &clear,
                                             &IID_ID3D12Resource, (void **)&target));
    D3D12_RESOURCE_DESC b = { D3D12_RESOURCE_DIMENSION_BUFFER, 0, 256 * 64, 1, 1, 1, DXGI_FORMAT_UNKNOWN,
                              { 1, 0 }, D3D12_TEXTURE_LAYOUT_ROW_MAJOR, 0 };
    TRY(ID3D12Device_CreateCommittedResource(dev, &cpu, 0, &b, D3D12_RESOURCE_STATE_COPY_DEST, NULL,
                                             &IID_ID3D12Resource, (void **)&copy));
    D3D12_CPU_DESCRIPTOR_HANDLE view;
#ifdef WIDL_EXPLICIT_AGGREGATE_RETURNS
    ID3D12DescriptorHeap_GetCPUDescriptorHandleForHeapStart(heap, &view);
#else
    view = ID3D12DescriptorHeap_GetCPUDescriptorHandleForHeapStart(heap);
#endif
    ID3D12Device_CreateRenderTargetView(dev, target, NULL, view);
    ID3D12GraphicsCommandList_ClearRenderTargetView(list, view, mint, 0, NULL);
    D3D12_RESOURCE_BARRIER bar = { .Type = D3D12_RESOURCE_BARRIER_TYPE_TRANSITION };
    bar.Transition.pResource = target;
    bar.Transition.Subresource = D3D12_RESOURCE_BARRIER_ALL_SUBRESOURCES;
    bar.Transition.StateBefore = D3D12_RESOURCE_STATE_RENDER_TARGET;
    bar.Transition.StateAfter = D3D12_RESOURCE_STATE_COPY_SOURCE;
    ID3D12GraphicsCommandList_ResourceBarrier(list, 1, &bar);
    D3D12_TEXTURE_COPY_LOCATION to = { copy, D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT };
    to.PlacedFootprint = (D3D12_PLACED_SUBRESOURCE_FOOTPRINT){ 0, { d.Format, 64, 64, 1, 256 } };
    D3D12_TEXTURE_COPY_LOCATION from = { target, D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX };
    ID3D12GraphicsCommandList_CopyTextureRegion(list, &to, 0, 0, 0, &from, NULL);
    TRY(ID3D12GraphicsCommandList_Close(list));
    ID3D12CommandList *all[] = { (ID3D12CommandList *)list };
    ID3D12CommandQueue_ExecuteCommandLists(queue, 1, all);
    TRY(ID3D12Device_CreateFence(dev, 0, 0, &IID_ID3D12Fence, (void **)&fence));
    TRY(ID3D12CommandQueue_Signal(queue, fence, 1));
    HANDLE done = CreateEventA(NULL, 0, 0, NULL);
    TRY(ID3D12Fence_SetEventOnCompletion(fence, 1, done));
    if (WaitForSingleObject(done, 20000)) { printf("GPU did not finish\n"); return 1; }
    unsigned char *pixels;
    TRY(ID3D12Resource_Map(copy, 0, NULL, (void **)&pixels));
    printf("pixel: %02x%02x%02x\n", pixels[0], pixels[1], pixels[2]);
    int ok = pixels[0] == 0x69 && pixels[1] == 0xEB && pixels[2] == 0xC6;
    printf(ok ? "D3D12 OK\n" : "D3D12 wrong pixel\n");
    return !ok;
}
