/* Keep Apple's compiler, then import the actual AIR of each requested function. */
#import <objc/message.h>

@protocol PCLM10CompiledFunction <NSObject>
- (uint64_t)bitCodeFileSize;
- (NSData *)bitcodeData;
@end

/* Import the whole allocation once; individual planes retain their own offset and pitch. */
static bool pclm10_surface_layout(IOSurfaceRef surface,NSUInteger plane,NSUInteger width,NSUInteger height,
                                 size_t *offset,size_t *row)
{
 if(!surface || !width || !height)return false;
 const size_t planes=IOSurfaceGetPlaneCount(surface);
 if(planes?plane>=planes:plane!=0)return false;
 const uintptr_t base=(uintptr_t)IOSurfaceGetBaseAddress(surface);
 const uintptr_t start=planes?(uintptr_t)IOSurfaceGetBaseAddressOfPlane(surface,plane):base;
 const size_t allocation=IOSurfaceGetAllocSize(surface);
 const size_t w=planes?IOSurfaceGetWidthOfPlane(surface,plane):IOSurfaceGetWidth(surface);
 const size_t h=planes?IOSurfaceGetHeightOfPlane(surface,plane):IOSurfaceGetHeight(surface);
 const size_t pitch=planes?IOSurfaceGetBytesPerRowOfPlane(surface,plane):IOSurfaceGetBytesPerRow(surface);
 if(!base || !start || start<base || start-base>=allocation || width>w || height>h || !pitch ||
    pitch>(allocation-(start-base))/height)return false;
 *offset=start-base;*row=pitch;return true;
}

static bool pclm10_surface_planes(IOSurfaceRef surface,NSUInteger plane,NSUInteger width,NSUInteger height,
                                 NmbIOSurfacePlane *layout)
{
 size_t offset=0,row=0;
 if(!pclm10_surface_layout(surface,plane,width,height,&offset,&row))return false;
 *layout={offset,row,IOSurfaceGetPixelFormat(surface),(uint32_t)plane,
          IOSurfaceGetWidth(surface),IOSurfaceGetHeight(surface),0,0};
 // iOS 16 also imports b3a8 as one RGB10A8_2P_XR10 texture over both planes.
 if(layout->pixel_format==0x62336138 && IOSurfaceGetPlaneCount(surface) && plane==0) {
  if(IOSurfaceGetPlaneCount(surface)!=2 ||
     !pclm10_surface_layout(surface,1,width,height,&offset,&row))return false;
  layout->alpha_offset=offset;layout->alpha_bytes_per_row=row;
 }
 return true;
}

/* Separate import budget: the original WebGL binding trace must not consume it. */
static void pclm10_trace_surface_import(IOSurfaceRef surface,NSUInteger plane,MTLTextureDescriptor *d,
                                       const NmbIOSurfacePlane &layout,const char *result)
{
 if(!surface || !IOSurfaceGetPlaneCount(surface))return;
 const char *program=getprogname();
 if(strcmp(program,"com.apple.WebKit.GPU") && strcmp(program,"com.apple.WebKit.WebContent") &&
    strcmp(program,"backboardd"))return;
 static std::atomic<unsigned> count;
 if(count.load(std::memory_order_relaxed)>=24 ||
    count.fetch_add(1,std::memory_order_relaxed)>=24)return;
 char line[320];
 snprintf(line,sizeof line,
  "PCLM10 SURFACE IMPORT: sid=%u sfmt=%08x plane=%llu/%zu fmt=%llu size=%llux%llu offset=%llu pitch=%llu alpha=%llu/%llu result=%s",
  IOSurfaceGetID(surface),(unsigned)IOSurfaceGetPixelFormat(surface),(unsigned long long)plane,
  IOSurfaceGetPlaneCount(surface),(unsigned long long)d.pixelFormat,
  (unsigned long long)d.width,(unsigned long long)d.height,
  (unsigned long long)layout.offset,(unsigned long long)layout.bytes_per_row,
  (unsigned long long)layout.alpha_offset,(unsigned long long)layout.alpha_bytes_per_row,result);
 sm2_logs(line);
}

/* Diagnostic only: observe both probe sizes without changing contents, seeds or synchronization. */
static void pclm10_trace_canvas(NBTexture *texture,const char *phase,const void *command,bool pixels)
{
 const auto d=texture.descriptor;
 if(!((d.width==240 && d.height==80) || (d.width==480 && d.height==160)))return;
 const char *program=getprogname();
 if(strcmp(program,"com.apple.WebKit.GPU") && strcmp(program,"backboardd"))return;
 static std::atomic<unsigned> count;
 // shortcut: cap each process at 96 records; use a targeted capture if this budget is exhausted.
 if(count.load(std::memory_order_relaxed)>=96 ||
    count.fetch_add(1,std::memory_order_relaxed)>=96)return;
 IOSurfaceRef surface=texture.surface;
 uint32_t pixel=0;bool sampled=false;
 size_t row=surface?IOSurfaceGetBytesPerRow(surface):0;
 if(pixels && surface && !IOSurfaceGetPlaneCount(surface) &&
    IOSurfaceGetBytesPerElement(surface)==4 && IOSurfaceGetWidth(surface)==d.width &&
    IOSurfaceGetHeight(surface)==d.height && row>=d.width*4 &&
    row<=IOSurfaceGetAllocSize(surface)/d.height) {
  const void *base=IOSurfaceGetBaseAddress(surface);
  if(base){memcpy(&pixel,(const char *)base+2*row+8,sizeof pixel);sampled=true;}
 }
 char line[480];
 snprintf(line,sizeof line,
  "PCLM10 CANVAS TRACE: phase=%s cb=%p tex=%p sid=%u sfmt=%08x size=%llux%llu type=%llu fmt=%llu levels=%llu samples=%llu usage=%llx options=%llx pitch=%zu seed=%u sampled=%u pixel=%08x",
  phase,command,(void *)texture.handle,surface?IOSurfaceGetID(surface):0,
  surface?(unsigned)IOSurfaceGetPixelFormat(surface):0,
  (unsigned long long)d.width,(unsigned long long)d.height,(unsigned long long)d.type,
  (unsigned long long)d.format,(unsigned long long)d.levels,(unsigned long long)d.samples,
  (unsigned long long)d.usage,(unsigned long long)d.options,row,
  surface?IOSurfaceGetSeed(surface):0,(unsigned)sampled,pixel);
 sm2_logs(line);
}

static NmbLibrary *
pclm10_source_function_library(id<MTLLibrary> library,NSString *name,NSError **error)
{
 id<MTLFunction> function=[library newFunctionWithName:name];
 if(!function) {
  if(error)*error=nbError(@"source library function was not found");
  return nullptr;
 }
 if(!methodABI(function,@selector(bitCodeFileSize),"Q16@0:8") ||
    !methodABI(function,@selector(bitcodeData),"@16@0:8")) {
  if(error)*error=nbError(@"the system function does not expose compiled AIR");
  return nullptr;
 }
 uint64_t size=[(id<PCLM10CompiledFunction>)function bitCodeFileSize];
 if(!size || size>64*1024*1024) {
  if(error)*error=nbError(@"the system function's AIR size is invalid");
  return nullptr;
 }
 __attribute__((objc_precise_lifetime)) NSData *data=[(id<PCLM10CompiledFunction>)function bitcodeData];
 if(![data isKindOfClass:[NSData class]] || !data.length || data.length>64*1024*1024) {
  if(error)*error=nbError(@"the system function returned invalid AIR");
  return nullptr;
 }
 NmbLibrary *handle=nmb_library_new(gDevice,data.bytes,data.length,true);
 if(!handle) {
  NBLOG(@"native-metal: source function %@ AIR refused: %@",name,lastError());
  if(error)*error=nbError(lastError());
 }
 return handle;
}

static id<MTLLibrary>
pclm10_source_library(id<MTLLibrary> native,NSError **error)
{
 if(!native)return nil;
 NBLibrary *library=[NBLibrary new];library.sourceLibrary=native;
 if(error)*error=nil;
 return (id<MTLLibrary>)library;
}

@implementation NBDeviceMethods (PCLM10SourceCompiler)
- (id<MTLLibrary>)newLibraryWithSource:(NSString *)source
                             options:(MTLCompileOptions *)options error:(NSError **)error
{
 const uint64_t began=nowUs();
 struct objc_super parent={self,class_getSuperclass(object_getClass(self))};
 typedef id<MTLLibrary> (*Compile)(struct objc_super *,SEL,NSString *,MTLCompileOptions *,NSError **)
     NS_RETURNS_RETAINED;
 id<MTLLibrary> native=((Compile)objc_msgSendSuper)(&parent,_cmd,source,options,error);
 id<MTLLibrary> library=pclm10_source_library(native,error);
 gTimeLibrary.add(began);
 return library;
}

- (void)newLibraryWithSource:(NSString *)source options:(MTLCompileOptions *)options
          completionHandler:(void (^)(id<MTLLibrary>,NSError *))completion
{
 const uint64_t began=nowUs();
 struct objc_super parent={self,class_getSuperclass(object_getClass(self))};
 typedef void (*Compile)(struct objc_super *,SEL,NSString *,MTLCompileOptions *,
                         void (^)(id<MTLLibrary>,NSError *));
 void (^wrapped)(id<MTLLibrary>,NSError *)=nil;
 if(completion)wrapped=^(id<MTLLibrary> native,NSError *error) {
  NSError *converted=error;
  id<MTLLibrary> library=pclm10_source_library(native,&converted);
  gTimeLibrary.add(began);
  completion(library,converted);
 };
 ((Compile)objc_msgSendSuper)(&parent,_cmd,source,options,wrapped);
}
@end
