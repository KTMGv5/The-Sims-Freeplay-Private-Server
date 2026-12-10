/*
 * SFPFreeCamPlugin.m — FreeCam & Unrestricted Camera Plugin (iOS 8.0+ / armv7 / MRC).
 *
 * Unlocks street-level low pitch/zoom, wide drone town overview, cinematic FOV presets,
 * live FOV steppers, and zoom range multipliers via SFPAddonHost Engine Bridge (API v4).
 */

#import <Foundation/Foundation.h>
#import <UIKit/UIKit.h>

#import "../SFPAddonAPI.h"
#import "../SFPTheme.h"

static NSString *const kSFPFreeCamPresetKey = @"sfp_freecam_preset";
static NSString *const kSFPFreeCamFOVKey    = @"sfp_freecam_fov";
static NSString *const kSFPFreeCamZoomKey   = @"sfp_freecam_zoom_mult";

static SFPAddonHost *SFPFCGetHost(void) {
    Class cls = NSClassFromString(@"SFPAddonHost");
    if (cls && [cls respondsToSelector:@selector(shared)]) {
        return (SFPAddonHost *)[cls performSelector:@selector(shared)];
    }
    return nil;
}

@interface SFPFreeCamPlugin : NSObject <SFPAddonPanelDelegate> {
@private
    BOOL _attached;
    SFPAddonHost *_host;
    UILabel *_statusLabel;
    UIButton *_streetBtn;
    UIButton *_droneBtn;
    UIButton *_cineBtn;
    UIButton *_stockBtn;
    UIButton *_zoomMultBtn;
    UIButton *_fovLabelBtn;
}
+ (instancetype)shared;
- (void)attachIfReady:(SFPAddonHost *)candidate;
@end

@implementation SFPFreeCamPlugin

+ (instancetype)shared {
    static SFPFreeCamPlugin *inst = nil;
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        inst = [[SFPFreeCamPlugin alloc] init];
    });
    return inst;
}

- (void)dealloc {
    [[NSNotificationCenter defaultCenter] removeObserver:self];
    [_host release]; _host = nil;
    [_statusLabel release]; _statusLabel = nil;
    [_streetBtn release]; _streetBtn = nil;
    [_droneBtn release]; _droneBtn = nil;
    [_cineBtn release]; _cineBtn = nil;
    [_stockBtn release]; _stockBtn = nil;
    [_zoomMultBtn release]; _zoomMultBtn = nil;
    [_fovLabelBtn release]; _fovLabelBtn = nil;
    [super dealloc];
}

- (void)onCoreDidInit:(NSNotification *)note {
    SFPAddonHost *h = [note.object isKindOfClass:NSClassFromString(@"SFPAddonHost")] ? (SFPAddonHost *)note.object : nil;
    [self attachIfReady:h];
}

- (void)attachIfReady:(SFPAddonHost *)candidate {
    @synchronized (self) {
        if (_attached) return;
        SFPAddonHost *h = candidate ?: SFPFCGetHost();
        if (!h) return;
        _attached = YES;
        _host = [h retain];
    }
    [_host registerAddonPanelDelegate:self];

    // Re-apply saved camera preset once engine vars finish registering after boot
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(4.0 * NSEC_PER_SEC)), dispatch_get_main_queue(), ^{
        NSUserDefaults *ud = [NSUserDefaults standardUserDefaults];
        NSInteger savedPreset = [ud integerForKey:kSFPFreeCamPresetKey];
        if (savedPreset > 0) {
            [self applyPresetIndex:savedPreset silent:YES];
        }
        double savedFov = [ud doubleForKey:kSFPFreeCamFOVKey];
        if (savedFov >= 30.0 && savedFov <= 90.0) {
            SFPAddonHost *h = _host ?: SFPFCGetHost();
            if ([h isEngineBridgeReady]) {
                [h setEngineVar:@"Camera/Near/FOV Y" value:savedFov];
                [h setEngineVar:@"Camera/Far/FOV Y" value:savedFov];
            }
        }
    });
    NSLog(@"[SFPFreeCamPlugin] Registered v%s with SFPAddonHost.", SFP_TWEAK_VERSION);
}

- (NSArray *)cameraVarKeys {
    return [NSArray arrayWithObjects:
            @"Camera/Pitch min",
            @"Camera/Pitch max",
            @"Camera/Town pitch min",
            @"Camera/Town pitch max",
            @"Camera/iPad/Min zoom",
            @"Camera/iPad/Max zoom",
            @"Camera/iPad/Max zoom map",
            @"Camera/iPhone/Min zoom build mode",
            @"Camera/iPhone/Max zoom build mode",
            @"Camera/Near/FOV Y",
            @"Camera/Far/FOV Y",
            @"Camera/Mansion rotate speed",
            @"Camera/Rotate deadzone",
            nil];
}

- (void)applyPresetIndex:(NSInteger)preset silent:(BOOL)silent {
    SFPAddonHost *h = _host ?: SFPFCGetHost();
    if (!h || ![h isEngineBridgeReady]) {
        if (!silent && h) {
            [h showToastOrAlertTitle:@"Addons Required" message:@"Install sfp-private-addons.deb for live camera control."];
        }
        return;
    }

    NSUserDefaults *ud = [NSUserDefaults standardUserDefaults];
    for (NSString *k in [self cameraVarKeys]) {
        [h resetEngineVar:k];
    }

    if (preset == 1) {
        // Street Level: ultra-low pitch + close indoor zoom
        [h setEngineVar:@"Camera/Pitch min" value:5.0];
        [h setEngineVar:@"Camera/Pitch max" value:85.0];
        [h setEngineVar:@"Camera/iPad/Min zoom" value:2.5];
        [h setEngineVar:@"Camera/iPhone/Min zoom build mode" value:2.5];
        [h setEngineVar:@"Camera/Near/FOV Y" value:52.0];
        [ud setDouble:52.0 forKey:kSFPFreeCamFOVKey];
    } else if (preset == 2) {
        // Drone Town: ultra-wide overview across lots & town map
        [h setEngineVar:@"Camera/iPad/Max zoom" value:120.0];
        [h setEngineVar:@"Camera/iPad/Max zoom map" value:180.0];
        [h setEngineVar:@"Camera/iPhone/Max zoom build mode" value:110.0];
        [h setEngineVar:@"Camera/Town pitch min" value:10.0];
        [h setEngineVar:@"Camera/Town pitch max" value:88.0];
        [h setEngineVar:@"Camera/Far/FOV Y" value:60.0];
        [ud setDouble:60.0 forKey:kSFPFreeCamFOVKey];
    } else if (preset == 3) {
        // Cinematic Wide: wider lens + smooth low deadzone rotation
        [h setEngineVar:@"Camera/Pitch min" value:6.0];
        [h setEngineVar:@"Camera/iPad/Min zoom" value:3.5];
        [h setEngineVar:@"Camera/iPad/Max zoom" value:95.0];
        [h setEngineVar:@"Camera/Near/FOV Y" value:64.0];
        [h setEngineVar:@"Camera/Far/FOV Y" value:68.0];
        [h setEngineVar:@"Camera/Mansion rotate speed" value:1.5];
        [h setEngineVar:@"Camera/Rotate deadzone" value:0.02];
        [ud setDouble:64.0 forKey:kSFPFreeCamFOVKey];
    } else {
        // Stock Reset
        [ud removeObjectForKey:kSFPFreeCamFOVKey];
        [ud setInteger:1 forKey:kSFPFreeCamZoomKey];
    }

    [ud setInteger:preset forKey:kSFPFreeCamPresetKey];
    [ud synchronize];
    [self refreshAddonUI];
    if (!silent) {
        NSString *lbl = (preset == 1) ? @"Street Level Camera active" :
                        ((preset == 2) ? @"Drone Town Camera active" :
                        ((preset == 3) ? @"Cinematic Wide FOV active" : @"Camera reset to stock limits"));
        [h showToastOrAlertTitle:@"FreeCam" message:lbl];
    }
}

#pragma mark - SFPAddonPanelDelegate

- (NSString *)addonDisplayName { return @"FreeCam"; }
- (NSString *)sfpPluginIdentifier { return @"com.sfp.plugin.freecam"; }
- (NSString *)sfpPluginDisplayName { return @"FreeCam & Street-Level Camera"; }
- (NSString *)sfpPluginVersion { return @SFP_TWEAK_VERSION; }
- (NSString *)sfpPluginMinRole { return @"player"; }
- (NSString *)sfpPluginDescription { return @"Street-level zoom, drone town view, and cinematic FOV sliders."; }
- (NSString *)addonStatusLine {
    NSInteger p = [[NSUserDefaults standardUserDefaults] integerForKey:kSFPFreeCamPresetKey];
    return (p == 1) ? @"StreetCam" : ((p == 2) ? @"DroneCam" : ((p == 3) ? @"CineFOV" : @"Cam: Stock"));
}

- (CGFloat)buildAddonUIInContainer:(UIView *)card startY:(CGFloat)startY width:(CGFloat)w controller:(UIViewController *)controller {
    (void)controller;
    CGFloat pad = 16.0f;
    CGFloat innerW = w - pad * 2.0f;
    CGFloat halfW = (innerW - 8.0f) * 0.5f;
    CGFloat y = startY + 4.0f;

    [card addSubview:SFPMaterialMakeEyebrow(@"FREECAM & UNRESTRICTED CAMERA",
                                            CGRectMake(pad + 2.0f, y, innerW - 4.0f, 15.0f),
                                            SFP_M3_ON_SURFACE_VAR_HEX)];
    y += 19.0f;

    UIView *box = SFPMaterialMakeCard(CGRectMake(pad, y, innerW, 184.0f), SFP_M3_CONTAINER_HEX, SFP_M3_RADIUS_CARD, 0.08f);
    [_statusLabel release];
    _statusLabel = [[UILabel alloc] initWithFrame:CGRectMake(12.0f, 8.0f, innerW - 24.0f, 20.0f)];
    _statusLabel.backgroundColor = [UIColor clearColor];
    _statusLabel.textColor = SFPColorFromHex(SFP_M3_ON_SURFACE_HEX, 1.0f);
    _statusLabel.font = [UIFont boldSystemFontOfSize:12.0f];
    _statusLabel.adjustsFontSizeToFitWidth = YES;
    [box addSubview:_statusLabel];

    CGFloat btnW = (innerW - 32.0f) * 0.5f;
    [_streetBtn release];
    _streetBtn = [SFPMaterialMakeButton(@"Street Level", CGRectMake(12.0f, 34.0f, btnW, 38.0f), SFPMaterialRoleNeutralTonal, SFP_M3_RADIUS_TILE, self, @selector(onPresetBtn:), 1) retain];
    [_droneBtn release];
    _droneBtn = [SFPMaterialMakeButton(@"Drone Town", CGRectMake(20.0f + btnW, 34.0f, btnW, 38.0f), SFPMaterialRoleNeutralTonal, SFP_M3_RADIUS_TILE, self, @selector(onPresetBtn:), 2) retain];
    [_cineBtn release];
    _cineBtn = [SFPMaterialMakeButton(@"Cinematic Wide", CGRectMake(12.0f, 78.0f, btnW, 38.0f), SFPMaterialRoleNeutralTonal, SFP_M3_RADIUS_TILE, self, @selector(onPresetBtn:), 3) retain];
    [_stockBtn release];
    _stockBtn = [SFPMaterialMakeButton(@"Stock Reset", CGRectMake(20.0f + btnW, 78.0f, btnW, 38.0f), SFPMaterialRoleNeutralTonal, SFP_M3_RADIUS_TILE, self, @selector(onPresetBtn:), 0) retain];

    [box addSubview:_streetBtn];
    [box addSubview:_droneBtn];
    [box addSubview:_cineBtn];
    [box addSubview:_stockBtn];

    CGFloat thirdW = (innerW - 36.0f) / 3.0f;
    [box addSubview:SFPMaterialMakeButton(@"FOV -5\u00B0", CGRectMake(12.0f, 124.0f, thirdW, 44.0f), SFPMaterialRoleSecondaryTonal, SFP_M3_RADIUS_TILE, self, @selector(onFovStep:), -5)];
    [_fovLabelBtn release];
    _fovLabelBtn = [SFPMaterialMakeButton(@"FOV: Auto", CGRectMake(18.0f + thirdW, 124.0f, thirdW, 44.0f), SFPMaterialRoleNeutralTonal, SFP_M3_RADIUS_TILE, self, @selector(onPresetBtn:), 0) retain];
    [box addSubview:_fovLabelBtn];
    [box addSubview:SFPMaterialMakeButton(@"FOV +5\u00B0", CGRectMake(24.0f + thirdW * 2.0f, 124.0f, thirdW, 44.0f), SFPMaterialRoleSecondaryTonal, SFP_M3_RADIUS_TILE, self, @selector(onFovStep:), 5)];

    [card addSubview:box];
    y += 190.0f;

    [_zoomMultBtn release];
    _zoomMultBtn = [SFPMaterialMakeButton(@"Zoom Range: 1x", CGRectMake(pad, y, halfW * 2.0f + 8.0f, 38.0f), SFPMaterialRoleTealTonal, SFP_M3_RADIUS_TILE, self, @selector(onCycleZoomMult), 0) retain];
    [card addSubview:_zoomMultBtn];
    y += 46.0f;

    [self refreshAddonUI];
    return y;
}

- (void)refreshAddonUI {
    NSUserDefaults *ud = [NSUserDefaults standardUserDefaults];
    NSInteger p = [ud integerForKey:kSFPFreeCamPresetKey];
    double fov = [ud doubleForKey:kSFPFreeCamFOVKey];
    NSInteger zMult = MAX(1, [ud integerForKey:kSFPFreeCamZoomKey]);

    if (_statusLabel) {
        NSString *pName = (p == 1) ? @"Street Level" : ((p == 2) ? @"Drone Town" : ((p == 3) ? @"Cinematic Wide" : @"Stock Limits"));
        _statusLabel.text = [NSString stringWithFormat:@"Mode: %@ · Zoom: %ldx", pName, (long)zMult];
    }
    if (_streetBtn) SFPMaterialStyleButton(_streetBtn, (p == 1) ? SFPMaterialRolePrimaryTonal : SFPMaterialRoleNeutralTonal, SFP_M3_RADIUS_TILE);
    if (_droneBtn) SFPMaterialStyleButton(_droneBtn, (p == 2) ? SFPMaterialRolePrimaryTonal : SFPMaterialRoleNeutralTonal, SFP_M3_RADIUS_TILE);
    if (_cineBtn) SFPMaterialStyleButton(_cineBtn, (p == 3) ? SFPMaterialRolePrimaryTonal : SFPMaterialRoleNeutralTonal, SFP_M3_RADIUS_TILE);
    if (_stockBtn) SFPMaterialStyleButton(_stockBtn, (p == 0) ? SFPMaterialRoleSecondaryTonal : SFPMaterialRoleNeutralTonal, SFP_M3_RADIUS_TILE);
    if (_fovLabelBtn) {
        NSString *fTitle = (fov >= 30.0) ? [NSString stringWithFormat:@"FOV: %.0f\u00B0", fov] : @"FOV: Stock";
        [_fovLabelBtn setTitle:fTitle forState:UIControlStateNormal];
    }
    if (_zoomMultBtn) {
        [_zoomMultBtn setTitle:[NSString stringWithFormat:@"Zoom Range Multiplier: %ldx", (long)zMult] forState:UIControlStateNormal];
    }
}

- (void)onPresetBtn:(UIButton *)sender {
    [self applyPresetIndex:sender.tag silent:NO];
}

- (void)onFovStep:(UIButton *)sender {
    SFPAddonHost *h = _host ?: SFPFCGetHost();
    if (!h || ![h isEngineBridgeReady]) {
        if (h) [h showToastOrAlertTitle:@"Addons Required" message:@"Install sfp-private-addons.deb first."];
        return;
    }
    NSUserDefaults *ud = [NSUserDefaults standardUserDefaults];
    double cur = [ud doubleForKey:kSFPFreeCamFOVKey];
    if (cur < 30.0) {
        double live = 0.0;
        if ([h readEngineVar:@"Camera/Near/FOV Y" value:&live min:NULL max:NULL] && live > 15.0) {
            cur = live;
        } else {
            cur = 45.0;
        }
    }
    double next = MIN(85.0, MAX(35.0, cur + (double)sender.tag));
    [h setEngineVar:@"Camera/Near/FOV Y" value:next];
    [h setEngineVar:@"Camera/Far/FOV Y" value:next];
    [ud setDouble:next forKey:kSFPFreeCamFOVKey];
    [ud synchronize];
    [self refreshAddonUI];
}

- (void)onCycleZoomMult {
    SFPAddonHost *h = _host ?: SFPFCGetHost();
    if (!h || ![h isEngineBridgeReady]) {
        if (h) [h showToastOrAlertTitle:@"Addons Required" message:@"Install sfp-private-addons.deb first."];
        return;
    }
    NSUserDefaults *ud = [NSUserDefaults standardUserDefaults];
    NSInteger cur = MAX(1, [ud integerForKey:kSFPFreeCamZoomKey]);
    NSInteger next = (cur == 1) ? 2 : ((cur == 2) ? 3 : 1);
    if (next == 1) {
        [h resetEngineVar:@"Camera/iPad/Max zoom"];
        [h resetEngineVar:@"Camera/iPad/Max zoom map"];
        [h resetEngineVar:@"Camera/iPhone/Max zoom build mode"];
    } else {
        [h setEngineVar:@"Camera/iPad/Max zoom" value:(next == 2 ? 90.0 : 140.0)];
        [h setEngineVar:@"Camera/iPad/Max zoom map" value:(next == 2 ? 150.0 : 220.0)];
        [h setEngineVar:@"Camera/iPhone/Max zoom build mode" value:(next == 2 ? 90.0 : 130.0)];
    }
    [ud setInteger:next forKey:kSFPFreeCamZoomKey];
    [ud synchronize];
    [self refreshAddonUI];
}

@end

__attribute__((constructor))
static void SFPFreeCamPluginInitialize(void) {
    NSAutoreleasePool *pool = [[NSAutoreleasePool alloc] init];
    SFPFreeCamPlugin *inst = [SFPFreeCamPlugin shared];
    [[NSNotificationCenter defaultCenter] addObserver:inst
                                             selector:@selector(onCoreDidInit:)
                                                 name:kSFPPrivateCoreDidInitNotification
                                               object:nil];
    [inst attachIfReady:nil];
    [pool drain];
}
