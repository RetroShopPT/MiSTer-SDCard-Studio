import Foundation
enum StudioLanguage { static var code="pt" }
@main struct AppUpdateChecks {
    static func main() async throws {
        let installed=StudioReleaseVersion("3.0.0-preview.3")!
        precondition(StudioReleaseVersion("v2.10.0")! < installed)
        precondition(StudioReleaseVersion("v3.0.0-beta.10")! > StudioReleaseVersion("v3.0.0-beta.2")!)
        precondition(StudioReleaseVersion("v3.0.0-rc.1")! > StudioReleaseVersion("v3.0.0-beta.10")!)
        precondition(StudioReleaseVersion("v3.0.0-build.3")!.newer(than:installed,build:3)==false)
        precondition(StudioReleaseVersion("v3.0.0-build.4")!.newer(than:installed,build:3))
        precondition(StudioReleaseVersion("v3.0.0")!.newer(than:installed,build:3))
        precondition(StudioReleaseVersion("v3.0.0/../x")==nil)
        let fixtures=["v2.9.0-rc.1","v3.0.0-beta.2","v3.0.0-beta.10","v3.0.0-build.2"].map {
            StudioPublicRelease(tag_name:$0,draft:false,prerelease:true,published_at:"2026-12-11")
        }+[StudioPublicRelease(tag_name:"v4.0.0",draft:true,prerelease:false,published_at:"2026-12-11")]
        precondition(StudioReleaseLookup.choose(fixtures,installed:installed,build:3,includePreviews:true)?.tag_name=="v3.0.0-beta.10")
        precondition(StudioReleaseLookup.choose(fixtures,installed:installed,build:3,includePreviews:false)==nil)
        let v2=StudioReleaseVersion("2.9.0-rc.2")!
        let candidates=["v2.8.0-build.36","v2.9.0-rc.1","v2.9.0-rc.3","v2.9.0-build.44","v3.0.0-beta.1"].map {
            StudioPublicRelease(tag_name:$0,draft:false,prerelease:true,published_at:"2026-12-11")
        }
        precondition(StudioReleaseLookup.choose(candidates,installed:v2,build:45,includePreviews:true,seriesOnly:true)?.tag_name=="v2.9.0-rc.3")
        precondition(StudioReleaseLookup.choose(candidates.filter{$0.tag_name != "v2.9.0-rc.3"},installed:v2,build:45,includePreviews:true,seriesOnly:true)==nil)
        if CommandLine.arguments.contains("--live") {
            let releases=try await StudioReleaseLookup.fetch()
            print("Public releases:",releases.count)
            print("Public tags:",releases.filter{!$0.draft}.map{ $0.tag_name }.joined(separator:", "))
            print("Newer than 2.9 RC2 build 45, 2.x channel:",StudioReleaseLookup.choose(releases,installed:v2,build:45,includePreviews:true,seriesOnly:true)?.tag_name ?? "none")
            print("Newer than 3 preview:",StudioReleaseLookup.choose(releases,installed:installed,build:3,includePreviews:true)?.tag_name ?? "none")
        }
        print("PASS application release comparison")
    }
}
