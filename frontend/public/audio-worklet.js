class VoiceFrameProcessor extends AudioWorkletProcessor {
  constructor(){super();this.samples=[];this.target=2048;}
  process(inputs){
    const channel=inputs[0]?.[0];
    if(!channel)return true;
    for(let i=0;i<channel.length;i++){
      const v=Math.max(-1,Math.min(1,channel[i]));
      this.samples.push(Math.round(v*32767));
      if(this.samples.length>=this.target){
        const frame=new Int16Array(this.samples);
        this.port.postMessage(frame,[frame.buffer]);
        this.samples=[];
      }
    }
    return true;
  }
}
registerProcessor("voice-frame-processor",VoiceFrameProcessor);
