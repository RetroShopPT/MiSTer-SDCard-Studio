import Foundation
@main struct Checks {
 static func main() {
    var count=0
    func expect(_ value: Bool) { precondition(value); count+=1 }
    let key=Data(repeating:1,count:32).base64EncodedString()
    for channel in ["stable","beta"] {
      let feed=StudioSparklePolicy.expectedFeed(channel)!
      let other=channel=="stable" ? "beta":"stable"
      expect(StudioSparklePolicy.configured(channel:channel,feed:feed,key:key,enabled:true))
      expect(!StudioSparklePolicy.configured(channel:channel,feed:feed,key:key,enabled:false))
      expect(!StudioSparklePolicy.configured(channel:channel,feed:nil,key:key,enabled:true))
      expect(!StudioSparklePolicy.configured(channel:channel,feed:feed,key:nil,enabled:true))
      expect(!StudioSparklePolicy.configured(channel:channel,feed:feed,key:"invalid",enabled:true))
      expect(!StudioSparklePolicy.configured(channel:channel,feed:StudioSparklePolicy.expectedFeed(other),key:key,enabled:true))
      expect(!StudioSparklePolicy.configured(channel:channel,feed:feed,key:Data(repeating:0,count:32).base64EncodedString(),enabled:true))
      let zip=URL(string:feed.replacingOccurrences(of:"appcast.xml",with:"Studio.zip"))!
      let display=channel=="stable" ? "3.2.2" : "3.3.0"
      func accept(_ item:String?,_ type:String,_ file:URL?,_ v:String,_ build:String)->Bool {
        StudioSparklePolicy.accepts(channel:channel,itemChannel:item,kind:type,file:file,display:v,version:build,installed:24)
      }
      expect(accept(channel,"application",zip,display,"25"))
      expect(!accept(other,"application",zip,display,"25"))
      expect(!accept(nil,"application",zip,display,"25"))
      expect(!accept(channel,"package",zip,display,"25"))
      expect(!accept(channel,"application",nil,display,"25"))
      expect(!accept(channel,"application",zip,"3.4.0","25"))
      expect(!accept(channel,"application",zip,display,"24"))
      expect(!accept(channel,"application",zip,display,"023"))
      expect(!accept(channel,"application",URL(string:"http://ultimatemister.com/updates/sdcard-studio/"+channel+"/Studio.zip"),display,"25"))
      expect(!accept(channel,"application",URL(string:"https://evil.example/Studio.zip"),display,"25"))
      expect(!accept(channel,"application",URL(string:feed.replacingOccurrences(of:"appcast.xml",with:"Studio.pkg")),display,"25"))
      expect(!accept(channel,"application",URL(string:feed.replacingOccurrences(of:"appcast.xml",with:"Studio.zip?other=1")),display,"25"))
    }
    for mask in 0..<64 {
      let bits=(0..<6).map{mask & (1<<$0) != 0}
      expect(StudioSparklePolicy.idle(connected:bits[0],card:bits[1],downloads:bits[2],refresh:bits[3],maintenance:bits[4],handoff:bits[5]) == (mask==1))
    }
    print("PASS \(count) Sparkle policy checks")
 }
}

