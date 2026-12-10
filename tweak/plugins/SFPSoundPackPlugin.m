/*
 * SFPSoundPackPlugin.m — Live Server Stream + Local Jukebox + Music Override Plugin (iOS 8.0+ / armv7 / MRC).
 *
 * Streams the 39 exported v119 tracks on-the-fly over HTTP 206 (`AVPlayer` + `AVURLAsset` CoreAudio decode)
 * from `<serverURL>/private/soundpacks` AND scans `/Library/Application Support/SFPPlugins/Music/`,
 * with an optional Override Game Music toggle.
 */

#import <Foundation/Foundation.h>
#import <UIKit/UIKit.h>
#import <AVFoundation/AVFoundation.h>
#import <CoreMedia/CoreMedia.h>
#import <objc/runtime.h>

#import "../SFPAddonAPI.h"
#import "../SFPTheme.h"

static NSString *const kSFPSoundMusicDir      = @"/Library/Application Support/SFPPlugins/Music";
static NSString *const kSFPSoundVolKey        = @"sfp_jukebox_volume";
static NSString *const kSFPSoundBannerKey     = @"sfp_jukebox_banner";
static NSString *const kSFPSoundOverrideKey   = @"sfp_jukebox_override_music";
static NSString *const kSFPSoundSrcLocalKey   = @"sfp_jukebox_src_local";

static SFPAddonHost *SFPSndGetHost(void) {
    Class cls = NSClassFromString(@"SFPAddonHost");
    if (cls && [cls respondsToSelector:@selector(shared)]) {
        return (SFPAddonHost *)[cls performSelector:@selector(shared)];
    }
    return nil;
}

static BOOL (*gOrigAVAudioPlayerPlay)(id self, SEL _cmd) = NULL;
static BOOL SFPSoundOverrideEnabled(void);
static BOOL SFPSoundIsOwnAudioPlayer(id obj);

static BOOL SFPHookedAVAudioPlayerPlay(id self, SEL _cmd) {
    if (SFPSoundOverrideEnabled() && !SFPSoundIsOwnAudioPlayer(self)) {
        @try {
            [(AVAudioPlayer *)self setVolume:0.0f];
        } @catch (NSException *e) {
            (void)e;
        }
        return NO;
    }
    return gOrigAVAudioPlayerPlay ? gOrigAVAudioPlayerPlay(self, _cmd) : NO;
}

static void SFPSoundInstallAudioHookOnce(void) {
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        Class cls = [AVAudioPlayer class];
        Method m = class_getInstanceMethod(cls, @selector(play));
        if (m) {
            gOrigAVAudioPlayerPlay = (BOOL (*)(id, SEL))method_getImplementation(m);
            method_setImplementation(m, (IMP)SFPHookedAVAudioPlayerPlay);
        }
    });
}

@interface SFPSoundPackPlugin : NSObject <SFPAddonPanelDelegate, AVAudioPlayerDelegate> {
@private
    BOOL _attached;
    SFPAddonHost *_host;
    NSMutableArray *_localTracks;
    NSMutableArray *_streamTracks;
    NSInteger _trackIndex;
    BOOL _useLocal;
    BOOL _fetchingStream;
    BOOL _isPlaying;
    AVAudioPlayer *_localPlayer;
    AVPlayer *_streamPlayer;
    id _endObserver;
    UILabel *_trackLabel;
    UIButton *_sourceBtn;
    UIButton *_playBtn;
    UIButton *_volBtn;
    UIButton *_overrideBtn;
    UIButton *_bannerBtn;
}
+ (instancetype)shared;
- (void)attachIfReady:(SFPAddonHost *)candidate;
- (AVAudioPlayer *)localPlayer;
@end

static BOOL SFPSoundOverrideEnabled(void) {
    return [[NSUserDefaults standardUserDefaults] boolForKey:kSFPSoundOverrideKey];
}

static BOOL SFPSoundIsOwnAudioPlayer(id obj) {
    return (obj != nil && obj == [[SFPSoundPackPlugin shared] localPlayer]);
}

@implementation SFPSoundPackPlugin

+ (instancetype)shared {
    static SFPSoundPackPlugin *inst = nil;
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        inst = [[SFPSoundPackPlugin alloc] init];
    });
    return inst;
}

- (id)init {
    self = [super init];
    if (self) {
        _localTracks = [[NSMutableArray alloc] init];
        _streamTracks = [[NSMutableArray alloc] init];
        _trackIndex = 0;
        _useLocal = [[NSUserDefaults standardUserDefaults] boolForKey:kSFPSoundSrcLocalKey];
        [self scanLocalTracks];
    }
    return self;
}

- (void)dealloc {
    [[NSNotificationCenter defaultCenter] removeObserver:self];
    [self stopAllPlayers];
    [_localTracks release]; _localTracks = nil;
    [_streamTracks release]; _streamTracks = nil;
    [_host release]; _host = nil;
    [_trackLabel release]; _trackLabel = nil;
    [_sourceBtn release]; _sourceBtn = nil;
    [_playBtn release]; _playBtn = nil;
    [_volBtn release]; _volBtn = nil;
    [_overrideBtn release]; _overrideBtn = nil;
    [_bannerBtn release]; _bannerBtn = nil;
    [super dealloc];
}

- (AVAudioPlayer *)localPlayer {
    return _localPlayer;
}

- (void)stopAllPlayers {
    if (_endObserver) {
        [[NSNotificationCenter defaultCenter] removeObserver:_endObserver];
        [_endObserver release];
        _endObserver = nil;
    }
    if (_localPlayer) {
        [_localPlayer stop];
        _localPlayer.delegate = nil;
        [_localPlayer release];
        _localPlayer = nil;
    }
    if (_streamPlayer) {
        [_streamPlayer pause];
        [_streamPlayer release];
        _streamPlayer = nil;
    }
    _isPlaying = NO;
}

- (void)scanLocalTracks {
    [_localTracks removeAllObjects];
    NSArray *items = [[NSFileManager defaultManager] contentsOfDirectoryAtPath:kSFPSoundMusicDir error:nil];
    if (!items) return;
    NSMutableArray *sorted = [NSMutableArray array];
    for (NSString *fn in items) {
        if ([fn hasPrefix:@"."]) continue;
        NSString *low = [fn lowercaseString];
        if ([low hasSuffix:@".mp3"] || [low hasSuffix:@".m4a"] || [low hasSuffix:@".wav"] || [low hasSuffix:@".aac"]) {
            [sorted addObject:[kSFPSoundMusicDir stringByAppendingPathComponent:fn]];
        }
    }
    [sorted sortUsingSelector:@selector(compare:)];
    [_localTracks addObjectsFromArray:sorted];
}

- (void)fetchServerTracksIfNeeded:(BOOL)force {
    if (_fetchingStream && !force) return;
    SFPAddonHost *h = _host ?: SFPSndGetHost();
    NSString *srv = h ? [h serverURL] : nil;
    if (!srv || [srv length] == 0) return;

    NSString *trimmed = [srv hasSuffix:@"/"] ? [srv substringToIndex:[srv length] - 1] : srv;
    NSURL *url = [NSURL URLWithString:[trimmed stringByAppendingString:@"/private/soundpacks"]];
    if (!url) return;

    _fetchingStream = YES;
    NSURLRequest *req = [NSURLRequest requestWithURL:url
                                         cachePolicy:NSURLRequestReloadIgnoringLocalCacheData
                                     timeoutInterval:8.0];
    [NSURLConnection sendAsynchronousRequest:req
                                       queue:[NSOperationQueue mainQueue]
                           completionHandler:^(NSURLResponse *resp, NSData *data, NSError *err) {
        (void)resp;
        NSMutableArray *parsed = [NSMutableArray array];
        if (data && !err) {
            id obj = [NSJSONSerialization JSONObjectWithData:data options:0 error:nil];
            if ([obj isKindOfClass:[NSDictionary class]]) {
                NSArray *tracks = [(NSDictionary *)obj objectForKey:@"tracks"];
                if ([tracks isKindOfClass:[NSArray class]]) {
                    for (id item in tracks) {
                        if (![item isKindOfClass:[NSDictionary class]]) continue;
                        NSDictionary *td = (NSDictionary *)item;
                        NSString *surl = [td objectForKey:@"stream_url"] ?: [td objectForKey:@"download_url"];
                        NSString *title = [td objectForKey:@"title"] ?: [td objectForKey:@"filename"];
                        if (!surl || [surl length] == 0) continue;
                        NSString *fullURL = [surl hasPrefix:@"http"] ? surl : [trimmed stringByAppendingString:surl];
                        [parsed addObject:[NSDictionary dictionaryWithObjectsAndKeys:
                                           fullURL, @"url",
                                           (title ?: @"Track"), @"title",
                                           nil]];
                    }
                }
            }
        }
        _fetchingStream = NO;
        if ([parsed count] > 0) {
            [_streamTracks removeAllObjects];
            [_streamTracks addObjectsFromArray:parsed];
        }
        [self refreshAddonUI];
    }];
}

- (float)savedVolume {
    NSUserDefaults *ud = [NSUserDefaults standardUserDefaults];
    if ([ud objectForKey:kSFPSoundVolKey] == nil) return 0.75f;
    float v = [ud floatForKey:kSFPSoundVolKey];
    return (v < 0.1f) ? 0.25f : ((v > 1.0f) ? 1.0f : v);
}

- (void)applyMusicOverrideToEngine:(BOOL)on {
    SFPAddonHost *h = _host ?: SFPSndGetHost();
    if (h && [h isEngineBridgeReady]) {
        if (on) {
            [h setEngineVar:@"Audio/Music Volume" value:0.0];
        } else {
            [h resetEngineVar:@"Audio/Music Volume"];
        }
    }
}

- (void)onCoreDidInit:(NSNotification *)note {
    SFPAddonHost *h = [note.object isKindOfClass:NSClassFromString(@"SFPAddonHost")] ? (SFPAddonHost *)note.object : nil;
    [self attachIfReady:h];
}

- (void)attachIfReady:(SFPAddonHost *)candidate {
    @synchronized (self) {
        if (_attached) return;
        SFPAddonHost *h = candidate ?: SFPSndGetHost();
        if (!h) return;
        _attached = YES;
        _host = [h retain];
    }
    SFPSoundInstallAudioHookOnce();
    [_host registerAddonPanelDelegate:self];
    [self fetchServerTracksIfNeeded:YES];

    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(3.5 * NSEC_PER_SEC)), dispatch_get_main_queue(), ^{
        if ([[NSUserDefaults standardUserDefaults] boolForKey:kSFPSoundOverrideKey]) {
            [self applyMusicOverrideToEngine:YES];
        }
        if ([[NSUserDefaults standardUserDefaults] boolForKey:kSFPSoundBannerKey]) {
            SFPAddonHost *h = _host ?: SFPSndGetHost();
            if (h) {
                [h setHUDStatus:@"v119 Stream Jukebox Ready" duration:3.0 isError:NO];
            }
        }
    });
    NSLog(@"[SFPSoundPackPlugin] Registered v%s (local=%lu).", SFP_TWEAK_VERSION, (unsigned long)[_localTracks count]);
}

- (NSInteger)activeTrackCount {
    return _useLocal ? (NSInteger)[_localTracks count] : (NSInteger)[_streamTracks count];
}

- (void)playCurrentTrack {
    if (_useLocal) {
        [self scanLocalTracks];
    } else if ([_streamTracks count] == 0) {
        [self fetchServerTracksIfNeeded:YES];
    }

    SFPAddonHost *h = _host ?: SFPSndGetHost();
    NSInteger count = [self activeTrackCount];
    if (count == 0) {
        if (h) {
            NSString *msg = _useLocal
                ? @"Drop .mp3/.m4a into\n/Library/Application Support/SFPPlugins/Music/"
                : @"Connecting to server track catalog (/private/soundpacks)...";
            [h showToastOrAlertTitle:@"No Tracks" message:msg];
        }
        [self refreshAddonUI];
        return;
    }

    if (_trackIndex < 0 || _trackIndex >= count) {
        _trackIndex = 0;
    }

    AVAudioSession *sess = [AVAudioSession sharedInstance];
    NSString *cat = SFPSoundOverrideEnabled() ? AVAudioSessionCategoryPlayback : AVAudioSessionCategoryAmbient;
    [sess setCategory:cat error:nil];
    [sess setActive:YES error:nil];

    [self stopAllPlayers];
    float vol = [self savedVolume];

    if (_useLocal) {
        NSString *path = [_localTracks objectAtIndex:(NSUInteger)_trackIndex];
        NSURL *url = [NSURL fileURLWithPath:path];
        NSError *err = nil;
        _localPlayer = [[AVAudioPlayer alloc] initWithContentsOfURL:url error:&err];
        if (_localPlayer && !err) {
            _localPlayer.delegate = self;
            _localPlayer.volume = vol;
            [_localPlayer prepareToPlay];
            [_localPlayer play];
            _isPlaying = YES;
        } else if (h) {
            [h showToastOrAlertTitle:@"Audio Error" message:(err ? [err localizedDescription] : @"Could not play file.")];
        }
    } else {
        NSDictionary *td = [_streamTracks objectAtIndex:(NSUInteger)_trackIndex];
        NSURL *url = [NSURL URLWithString:[td objectForKey:@"url"]];
        if (url) {
            AVURLAsset *asset = [AVURLAsset URLAssetWithURL:url options:nil];
            AVPlayerItem *item = [AVPlayerItem playerItemWithAsset:asset];
            _streamPlayer = [[AVPlayer alloc] initWithPlayerItem:item];
            _streamPlayer.volume = vol;
            __block SFPSoundPackPlugin *weakSelf = self;
            _endObserver = [[[NSNotificationCenter defaultCenter] addObserverForName:AVPlayerItemDidPlayToEndTimeNotification
                                                                              object:item
                                                                               queue:[NSOperationQueue mainQueue]
                                                                          usingBlock:^(NSNotification *n) {
                (void)n;
                [weakSelf onNextTrack];
            }] retain];
            [_streamPlayer play];
            _isPlaying = YES;
        }
    }
    [self refreshAddonUI];
}

- (void)audioPlayerDidFinishPlaying:(AVAudioPlayer *)player successfully:(BOOL)flag {
    (void)player;
    NSInteger count = [self activeTrackCount];
    if (flag && count > 0) {
        _trackIndex = (_trackIndex + 1) % count;
        [self playCurrentTrack];
    } else {
        _isPlaying = NO;
        [self refreshAddonUI];
    }
}

#pragma mark - SFPAddonPanelDelegate

- (NSString *)addonDisplayName { return @"Jukebox"; }
- (NSString *)sfpPluginIdentifier { return @"com.sfp.plugin.soundpack"; }
- (NSString *)sfpPluginDisplayName { return @"Live Server Stream & Jukebox"; }
- (NSString *)sfpPluginVersion { return @SFP_TWEAK_VERSION; }
- (NSString *)sfpPluginMinRole { return @"player"; }
- (NSString *)sfpPluginDescription { return @"On-device CoreAudio HTTP 206 streaming of 39 v119 tracks + local jukebox & music override."; }
- (NSString *)addonStatusLine {
    return _isPlaying
        ? (_useLocal ? @"Local Playing" : @"Streaming v119")
        : [NSString stringWithFormat:@"%lu Stream", (unsigned long)[_streamTracks count]];
}

- (CGFloat)buildAddonUIInContainer:(UIView *)card startY:(CGFloat)startY width:(CGFloat)w controller:(UIViewController *)controller {
    (void)controller;
    [self scanLocalTracks];
    [self fetchServerTracksIfNeeded:NO];

    CGFloat pad = 16.0f;
    CGFloat innerW = w - pad * 2.0f;
    CGFloat btnW = (innerW - 32.0f) * 0.5f;
    CGFloat thirdW = (innerW - 40.0f) / 3.0f;
    CGFloat y = startY + 4.0f;

    [card addSubview:SFPMaterialMakeEyebrow(@"LIVE SERVER STREAM & JUKEBOX",
                                            CGRectMake(pad + 2.0f, y, innerW - 4.0f, 15.0f),
                                            SFP_M3_ON_SURFACE_VAR_HEX)];
    y += 19.0f;

    UIView *box = SFPMaterialMakeCard(CGRectMake(pad, y, innerW, 180.0f), SFP_M3_CONTAINER_HEX, SFP_M3_RADIUS_CARD, 0.08f);
    [_trackLabel release];
    _trackLabel = [[UILabel alloc] initWithFrame:CGRectMake(12.0f, 8.0f, innerW - 24.0f, 22.0f)];
    _trackLabel.backgroundColor = [UIColor clearColor];
    _trackLabel.textColor = SFPColorFromHex(SFP_M3_ON_SURFACE_HEX, 1.0f);
    _trackLabel.font = [UIFont boldSystemFontOfSize:12.0f];
    _trackLabel.adjustsFontSizeToFitWidth = YES;
    [box addSubview:_trackLabel];

    UIButton *prevBtn = SFPMaterialMakeButton(@"Prev", CGRectMake(12.0f, 36.0f, thirdW, 38.0f), SFPMaterialRoleNeutralTonal, SFP_M3_RADIUS_TILE, self, @selector(onPrevTrack), 0);
    [_playBtn release];
    _playBtn = [SFPMaterialMakeButton(@"Stream Play", CGRectMake(20.0f + thirdW, 36.0f, thirdW, 38.0f), SFPMaterialRolePrimaryTonal, SFP_M3_RADIUS_TILE, self, @selector(onPlayPause), 0) retain];
    UIButton *nextBtn = SFPMaterialMakeButton(@"Next", CGRectMake(28.0f + thirdW * 2.0f, 36.0f, thirdW, 38.0f), SFPMaterialRoleSecondaryTonal, SFP_M3_RADIUS_TILE, self, @selector(onNextTrack), 0);
    [box addSubview:prevBtn];
    [box addSubview:_playBtn];
    [box addSubview:nextBtn];

    [_sourceBtn release];
    _sourceBtn = [SFPMaterialMakeButton(@"Source: Server", CGRectMake(12.0f, 82.0f, btnW, 38.0f), SFPMaterialRoleTealTonal, SFP_M3_RADIUS_TILE, self, @selector(onToggleSource), 0) retain];
    [_volBtn release];
    _volBtn = [SFPMaterialMakeButton(@"Volume: 75%", CGRectMake(20.0f + btnW, 82.0f, btnW, 38.0f), SFPMaterialRoleNeutralTonal, SFP_M3_RADIUS_TILE, self, @selector(onCycleVolume), 0) retain];
    [box addSubview:_sourceBtn];
    [box addSubview:_volBtn];

    [_overrideBtn release];
    _overrideBtn = [SFPMaterialMakeButton(@"Override Game: OFF", CGRectMake(12.0f, 128.0f, btnW, 38.0f), SFPMaterialRoleNeutralTonal, SFP_M3_RADIUS_TILE, self, @selector(onToggleOverride), 0) retain];
    [_bannerBtn release];
    _bannerBtn = [SFPMaterialMakeButton(@"Launch Banner: OFF", CGRectMake(20.0f + btnW, 128.0f, btnW, 38.0f), SFPMaterialRoleNeutralTonal, SFP_M3_RADIUS_TILE, self, @selector(onToggleBanner), 0) retain];
    [box addSubview:_overrideBtn];
    [box addSubview:_bannerBtn];

    [card addSubview:box];
    [self refreshAddonUI];
    return y + 188.0f;
}

- (void)refreshAddonUI {
    NSInteger count = [self activeTrackCount];
    if (_trackLabel) {
        if (count == 0) {
            _trackLabel.text = _useLocal ? @"Add .mp3/.m4a to SFPPlugins/Music/" : @"Loading 39 server tracks...";
        } else {
            NSInteger idx = (_trackIndex >= 0 && _trackIndex < count) ? _trackIndex : 0;
            NSString *title = _useLocal
                ? [[_localTracks objectAtIndex:(NSUInteger)idx] lastPathComponent]
                : [[_streamTracks objectAtIndex:(NSUInteger)idx] objectForKey:@"title"];
            _trackLabel.text = [NSString stringWithFormat:@"%@ (%ld/%ld): %@",
                                _isPlaying ? (_useLocal ? @"Playing" : @"Streaming") : @"Ready",
                                (long)(idx + 1),
                                (long)count,
                                title];
        }
    }
    if (_playBtn) {
        [_playBtn setTitle:(_isPlaying ? @"Pause" : @"Play") forState:UIControlStateNormal];
        SFPMaterialStyleButton(_playBtn, _isPlaying ? SFPMaterialRoleTealTonal : SFPMaterialRolePrimaryTonal, SFP_M3_RADIUS_TILE);
    }
    if (_sourceBtn) {
        [_sourceBtn setTitle:(_useLocal
            ? [NSString stringWithFormat:@"Source: Local (%lu)", (unsigned long)[_localTracks count]]
            : [NSString stringWithFormat:@"Source: Server (%lu)", (unsigned long)[_streamTracks count]])
                  forState:UIControlStateNormal];
        SFPMaterialStyleButton(_sourceBtn, _useLocal ? SFPMaterialRoleSecondaryTonal : SFPMaterialRoleTealTonal, SFP_M3_RADIUS_TILE);
    }
    if (_volBtn) {
        int pct = (int)lroundf([self savedVolume] * 100.0f);
        [_volBtn setTitle:[NSString stringWithFormat:@"Volume: %d%%", pct] forState:UIControlStateNormal];
    }
    if (_overrideBtn) {
        BOOL ov = SFPSoundOverrideEnabled();
        [_overrideBtn setTitle:(ov ? @"Override Music: ON" : @"Override Music: OFF") forState:UIControlStateNormal];
        SFPMaterialStyleButton(_overrideBtn, ov ? SFPMaterialRoleVioletTonal : SFPMaterialRoleNeutralTonal, SFP_M3_RADIUS_TILE);
    }
    if (_bannerBtn) {
        BOOL on = [[NSUserDefaults standardUserDefaults] boolForKey:kSFPSoundBannerKey];
        [_bannerBtn setTitle:(on ? @"Launch Banner: ON" : @"Launch Banner: OFF") forState:UIControlStateNormal];
        SFPMaterialStyleButton(_bannerBtn, on ? SFPMaterialRolePrimaryTonal : SFPMaterialRoleNeutralTonal, SFP_M3_RADIUS_TILE);
    }
}

- (void)onPlayPause {
    if (_isPlaying) {
        if (_localPlayer) [_localPlayer pause];
        if (_streamPlayer) [_streamPlayer pause];
        _isPlaying = NO;
        [self refreshAddonUI];
    } else if ((_useLocal && _localPlayer) || (!_useLocal && _streamPlayer)) {
        if (_useLocal) [_localPlayer play];
        else [_streamPlayer play];
        _isPlaying = YES;
        [self refreshAddonUI];
    } else {
        [self playCurrentTrack];
    }
}

- (void)onNextTrack {
    NSInteger count = [self activeTrackCount];
    if (count > 0) _trackIndex = (_trackIndex + 1) % count;
    [self playCurrentTrack];
}

- (void)onPrevTrack {
    NSInteger count = [self activeTrackCount];
    if (count > 0) _trackIndex = (_trackIndex - 1 + count) % count;
    [self playCurrentTrack];
}

- (void)onToggleSource {
    [self stopAllPlayers];
    _useLocal = !_useLocal;
    _trackIndex = 0;
    NSUserDefaults *ud = [NSUserDefaults standardUserDefaults];
    [ud setBool:_useLocal forKey:kSFPSoundSrcLocalKey];
    [ud synchronize];
    if (!_useLocal && [_streamTracks count] == 0) {
        [self fetchServerTracksIfNeeded:YES];
    }
    [self refreshAddonUI];
}

- (void)onToggleOverride {
    NSUserDefaults *ud = [NSUserDefaults standardUserDefaults];
    BOOL next = ![ud boolForKey:kSFPSoundOverrideKey];
    [ud setBool:next forKey:kSFPSoundOverrideKey];
    [ud synchronize];
    [self applyMusicOverrideToEngine:next];
    [self refreshAddonUI];
}

- (void)onCycleVolume {
    float cur = [self savedVolume];
    float next = (cur < 0.30f) ? 0.50f : ((cur < 0.60f) ? 0.75f : ((cur < 0.90f) ? 1.00f : 0.25f));
    NSUserDefaults *ud = [NSUserDefaults standardUserDefaults];
    [ud setFloat:next forKey:kSFPSoundVolKey];
    [ud synchronize];
    if (_localPlayer) _localPlayer.volume = next;
    if (_streamPlayer) _streamPlayer.volume = next;
    [self refreshAddonUI];
}

- (void)onToggleBanner {
    NSUserDefaults *ud = [NSUserDefaults standardUserDefaults];
    BOOL next = ![ud boolForKey:kSFPSoundBannerKey];
    [ud setBool:next forKey:kSFPSoundBannerKey];
    [ud synchronize];
    [self refreshAddonUI];
}

@end

__attribute__((constructor))
static void SFPSoundPackPluginInitialize(void) {
    NSAutoreleasePool *pool = [[NSAutoreleasePool alloc] init];
    SFPSoundPackPlugin *inst = [SFPSoundPackPlugin shared];
    [[NSNotificationCenter defaultCenter] addObserver:inst
                                             selector:@selector(onCoreDidInit:)
                                                 name:kSFPPrivateCoreDidInitNotification
                                               object:nil];
    [inst attachIfReady:nil];
    [pool drain];
}
