#!/bin/sh
# Dextend | Developed by Overev
set -eu
src=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
out=$1
cc=$YAMAHA_MUSL_PREFIX/bin/musl-gcc
# musl-gcc drives the ARM GCC frontend. Install the matching arm-linux-gnueabi
# C++ frontend, or point GCC at an extracted cc1plus through COMPILER_PATH.
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$work"
if [ -n "${DEXTEND_OPENH264_ARCHIVE:-}" ]; then
    cp "$DEXTEND_OPENH264_ARCHIVE" openh264.tar.gz
else
    curl --fail --location --max-time 120 https://codeload.github.com/cisco/openh264/tar.gz/refs/tags/v2.7.0 -o openh264.tar.gz
fi
echo '5178775c8b440073e70920e97d195efff721c0e56d0a78cc82c919e95d54924d  openh264.tar.gz' | sha256sum -c -
tar xf openh264.tar.gz
cd openh264-2.7.0
# Only the startup probe decodes IDRs locally. Drop inter prediction and codec
# trace formatting from this private copy of the checksum-pinned dependency.
patch --fuzz=0 -p1 <<'IDR_PATCH'
--- a/codec/common/src/utils.cpp
+++ b/codec/common/src/utils.cpp
@@ -50,27 +50,4 @@

 void WelsLog (SLogContext* logCtx, int32_t iLevel, const char* kpFmt, ...) {
-  va_list vl;
-  char pTraceTag[MAX_LOG_SIZE] = {0};
-  switch (iLevel) {
-  case WELS_LOG_ERROR:
-    WelsSnprintf (pTraceTag, MAX_LOG_SIZE, "[OpenH264] this = 0x%p, Error:", logCtx->pCodecInstance);
-    break;
-  case WELS_LOG_WARNING:
-    WelsSnprintf (pTraceTag, MAX_LOG_SIZE, "[OpenH264] this = 0x%p, Warning:", logCtx->pCodecInstance);
-    break;
-  case WELS_LOG_INFO:
-    WelsSnprintf (pTraceTag, MAX_LOG_SIZE, "[OpenH264] this = 0x%p, Info:", logCtx->pCodecInstance);
-    break;
-  case WELS_LOG_DEBUG:
-    WelsSnprintf (pTraceTag, MAX_LOG_SIZE, "[OpenH264] this = 0x%p, Debug:", logCtx->pCodecInstance);
-    break;
-  default:
-    WelsSnprintf (pTraceTag, MAX_LOG_SIZE, "[OpenH264] this = 0x%p, Detail:", logCtx->pCodecInstance);
-    break;
-  }
-  WelsStrcat (pTraceTag, MAX_LOG_SIZE, kpFmt);
-  va_start (vl, kpFmt);
-  logCtx->pfLog (logCtx->pLogCtx, iLevel, pTraceTag, vl);
-  va_end (vl);
 }

--- a/codec/decoder/core/src/decode_slice.cpp
+++ b/codec/decoder/core/src/decode_slice.cpp
@@ -339,13 +339,4 @@
   } else if (IS_INTRA (pCurDqLayer->pDec->pMbType[pCurDqLayer->iMbXyIndex])) {
     WelsMbIntraPredictionConstruction (pCtx, pCurDqLayer, 1);
-  } else if (IS_INTER (pCurDqLayer->pDec->pMbType[pCurDqLayer->iMbXyIndex])) { //InterMB
-    if (0 == pCurDqLayer->pCbp[pCurDqLayer->iMbXyIndex]) { //uiCbp==0 include SKIP
-      if (!CheckRefPics (pCtx)) {
-        return ERR_INFO_MB_RECON_FAIL;
-      }
-      return WelsMbInterPrediction (pCtx, pCurDqLayer);
-    } else {
-      WelsMbInterConstruction (pCtx, pCurDqLayer);
-    }
   } else {
     WelsLog (& (pCtx->sLogCtx), WELS_LOG_WARNING, "WelsTargetMbConstruction():::::Unknown MB type: %d",
@@ -1527,4 +1518,5 @@
   PWelsDecMbFunc pDecMbFunc;

+  if (pSliceHeader->eSliceType != I_SLICE) return dsBitstreamError;
   pSlice->iTotalMbInCurSlice = 0; //initialize at the starting of slice decoding.

@@ -1538,18 +1530,7 @@
       return dsBitstreamError;
     }
-    if (P_SLICE == pSliceHeader->eSliceType)
-      pDecMbFunc = WelsDecodeMbCabacPSlice;
-    else if (B_SLICE == pSliceHeader->eSliceType)
-      pDecMbFunc = WelsDecodeMbCabacBSlice;
-    else //I_SLICE. B_SLICE is being supported
-      pDecMbFunc = WelsDecodeMbCabacISlice;
+    pDecMbFunc = WelsDecodeMbCabacISlice;
   } else {
-    if (P_SLICE == pSliceHeader->eSliceType) {
-      pDecMbFunc = WelsDecodeMbCavlcPSlice;
-    } else if (B_SLICE == pSliceHeader->eSliceType) {
-      pDecMbFunc = WelsDecodeMbCavlcBSlice;
-    } else { //I_SLICE
-      pDecMbFunc = WelsDecodeMbCavlcISlice;
-    }
+    pDecMbFunc = WelsDecodeMbCavlcISlice;
   }

@@ -1634,4 +1615,5 @@
   PWelsDecMbFunc pDecMbFunc;

+  if (pSliceHeader->eSliceType != I_SLICE) return dsBitstreamError;
   pSlice->iTotalMbInCurSlice = 0; //initialize at the starting of slice decoding.

@@ -1645,18 +1627,7 @@
       return dsBitstreamError;
     }
-    if (P_SLICE == pSliceHeader->eSliceType)
-      pDecMbFunc = WelsDecodeMbCabacPSlice;
-    else if (B_SLICE == pSliceHeader->eSliceType)
-      pDecMbFunc = WelsDecodeMbCabacBSlice;
-    else //I_SLICE. B_SLICE is being supported
-      pDecMbFunc = WelsDecodeMbCabacISlice;
+    pDecMbFunc = WelsDecodeMbCabacISlice;
   } else {
-    if (P_SLICE == pSliceHeader->eSliceType) {
-      pDecMbFunc = WelsDecodeMbCavlcPSlice;
-    } else if (B_SLICE == pSliceHeader->eSliceType) {
-      pDecMbFunc = WelsDecodeMbCavlcBSlice;
-    } else { //I_SLICE
-      pDecMbFunc = WelsDecodeMbCavlcISlice;
-    }
+    pDecMbFunc = WelsDecodeMbCavlcISlice;
   }

IDR_PATCH
flags='-Os -march=armv7-a -mthumb -flto -ffunction-sections -fdata-sections'
make -j"${YAMAHA_BUILD_JOBS:-4}" OS=linux ARCH=arm USE_ASM=No CC="$cc" CXX="$cc" \
    AR=arm-linux-gnueabi-gcc-ar CFLAGS="$flags" CXXFLAGS='-fno-rtti -fno-exceptions -fno-threadsafe-statics' libdecoder.a libcommon.a
"$cc" $flags -std=c++14 -fno-rtti -fno-exceptions -static -Wl,--gc-sections,-z,max-page-size=4096 \
    -Icodec/api/wels "$src/src/native/check-picture.cpp" libdecoder.a libcommon.a -lpthread -lm -o "$out/check-picture"
arm-linux-gnueabi-strip "$out/check-picture"
cp LICENSE "$out/third-party/OpenH264-LICENSE.txt"
