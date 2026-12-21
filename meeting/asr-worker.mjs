// Local-only experimental ASR. Vendor assets must be installed separately.
try {
 const {pipeline,env}=await import('./asr-assets/transformers.min.js');
 env.allowRemoteModels=false;
 env.allowLocalModels=true;
 env.localModelPath=new URL('./asr-assets/models/',import.meta.url).href;
 env.backends.onnx.wasm.wasmPaths=new URL('./asr-assets/',import.meta.url).href;
 env.backends.onnx.wasm.numThreads=1;
 const asr=await pipeline('automatic-speech-recognition','onnx-community/whisper-tiny',{device:'wasm',dtype:'q8',local_files_only:true});
 self.onmessage=async ({data})=>{
  try{
   if(!(data.pcm instanceof Float32Array)||data.pcm.length>960000)throw Error('Invalid PCM');
   const result=await asr(data.pcm,{language:'korean',task:'transcribe',chunk_length_s:20,stride_length_s:3});
   self.postMessage({type:'result',text:result.text});
  }catch(e){self.postMessage({type:'error',message:String(e.message)})}
 };
 self.postMessage({type:'ready'});
}catch(e){self.postMessage({type:'error',message:'로컬 모델 또는 실행 파일 준비 필요: '+e.message})}
