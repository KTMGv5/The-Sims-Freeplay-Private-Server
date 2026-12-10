/*
 * SFPBuildQoLPlugin.m — Build Mode & Town Quality-of-Life Plugin (iOS 8.0+ / armv7 / MRC).
 *
 * Unlocks Build Ultra-Zoom, Lucky Spin Auto-Spin, 1-tap Clear New Badges & Tutorials,
 * plus Dev/Admin-only CAS Ownership Override via SFPAddonHost Engine Bridge (API v4).
 */

#import <Foundation/Foundation.h>
#import <UIKit/UIKit.h>

#import "../SFPAddonAPI.h"
#import "../SFPTheme.h"

static NSString *const kSFPQoLBuildZoomKey = @"sfp_qol_build_zoom";
static NSString *const kSFPQoLAutoSpinKey  = @"sfp_qol_auto_spin";
static NSString *const kSFPQoLCasOwnedKey  = @"sfp_qol_cas_override";

static SFPAddonHost *SFPQoLGetHost(void) {
    Class cls = NSClassFromString(@"SFPAddonHost");
    if (cls && [cls respondsToSelector:@selector(shared)]) {
        return (SFPAddonHost *)[cls performSelector:@selector(shared)];
    }
    return nil;
}

@interface SFPBuildQoLPlugin : NSObject <SFPAddonPanelDelegate> {
@private
    BOOL _attached;
    SFPAddonHost *_host;
    UIButton *_zoomBtn;
    UIButton *_spinBtn;
    UIButton *_casBtn;
}
+ (instancetype)shared;
- (void)attachIfReady:(SFPAddonHost *)candidate;
@end

@implementation SFPBuildQoLPlugin

+ (instancetype)shared {
    static SFPBuildQoLPlugin *inst = nil;
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        inst = [[SFPBuildQoLPlugin alloc] init];
    });
    return inst;
}

- (void)dealloc {
    [[NSNotificationCenter defaultCenter] removeObserver:self];
    [_host release]; _host = nil;
    [_zoomBtn release]; _zoomBtn = nil;
    [_spinBtn release]; _spinBtn = nil;
    [_casBtn release]; _casBtn = nil;
    [super dealloc];
}

- (void)onCoreDidInit:(NSNotification *)note {
    SFPAddonHost *h = [note.object isKindOfClass:NSClassFromString(@"SFPAddonHost")] ? (SFPAddonHost *)note.object : nil;
    [self attachIfReady:h];
}

- (void)attachIfReady:(SFPAddonHost *)candidate {
    @synchronized (self) {
        if (_attached) return;
        SFPAddonHost *h = candidate ?: SFPQoLGetHost();
        if (!h) return;
        _attached = YES;
        _host = [h retain];
    }
    [_host registerAddonPanelDelegate:self];

    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(4.2 * NSEC_PER_SEC)), dispatch_get_main_queue(), ^{
        SFPAddonHost *h = _host ?: SFPQoLGetHost();
        if (!h || ![h isEngineBridgeReady]) return;
        NSUserDefaults *ud = [NSUserDefaults standardUserDefaults];
        if ([ud boolForKey:kSFPQoLBuildZoomKey]) {
            [h setEngineVar:@"Camera/iPhone/Max zoom build mode" value:95.0];
            [h setEngineVar:@"Camera/iPhone/Min zoom build mode" value:2.5];
            [h setEngineVar:@"Camera/iPad/Max zoom" value:95.0];
        }
        if ([ud boolForKey:kSFPQoLAutoSpinKey]) {
            [h setEngineVar:@"Game/UI/Lucky Spin/Auto Spin" value:1.0];
        }
        if ([h isDevUser] && [ud boolForKey:kSFPQoLCasOwnedKey]) {
            [h setEngineVar:@"Game/CAS/Ownership override" value:1.0];
        }
    });
    NSLog(@"[SFPBuildQoLPlugin] Registered v%s with SFPAddonHost.", SFP_TWEAK_VERSION);
}

#pragma mark - SFPAddonPanelDelegate

- (NSString *)addonDisplayName { return @"BuildQoL"; }
- (NSString *)sfpPluginIdentifier { return @"com.sfp.plugin.buildqol"; }
- (NSString *)sfpPluginDisplayName { return @"Build Mode & Town QoL"; }
- (NSString *)sfpPluginVersion { return @SFP_TWEAK_VERSION; }
- (NSString *)sfpPluginMinRole { return @"player"; }
- (NSString *)sfpPluginDescription { return @"Build zoom unlock, Lucky Spin Auto-Spin, Clear New Badges/Tutorials."; }
- (NSString *)addonStatusLine {
    NSUserDefaults *ud = [NSUserDefaults standardUserDefaults];
    return [ud boolForKey:kSFPQoLBuildZoomKey] ? @"BuildZoom" : @"QoL Ready";
}

- (CGFloat)buildAddonUIInContainer:(UIView *)card startY:(CGFloat)startY width:(CGFloat)w controller:(UIViewController *)controller {
    (void)controller;
    SFPAddonHost *h = _host ?: SFPQoLGetHost();
    BOOL isDev = (h && [h isDevUser]);
    CGFloat pad = 16.0f;
    CGFloat innerW = w - pad * 2.0f;
    CGFloat btnW = (innerW - 32.0f) * 0.5f;
    CGFloat cardH = isDev ? 148.0f : 102.0f;
    CGFloat y = startY + 4.0f;

    [card addSubview:SFPMaterialMakeEyebrow(@"BUILD MODE & TOWN QUALITY OF LIFE",
                                            CGRectMake(pad + 2.0f, y, innerW - 4.0f, 15.0f),
                                            SFP_M3_ON_SURFACE_VAR_HEX)];
    y += 19.0f;

    UIView *box = SFPMaterialMakeCard(CGRectMake(pad, y, innerW, cardH), SFP_M3_CONTAINER_HEX, SFP_M3_RADIUS_CARD, 0.08f);
    [_zoomBtn release];
    _zoomBtn = [SFPMaterialMakeButton(@"Build Zoom: OFF", CGRectMake(12.0f, 10.0f, btnW, 38.0f), SFPMaterialRoleNeutralTonal, SFP_M3_RADIUS_TILE, self, @selector(onToggleBuildZoom), 0) retain];
    [_spinBtn release];
    _spinBtn = [SFPMaterialMakeButton(@"Auto-Spin: OFF", CGRectMake(20.0f + btnW, 10.0f, btnW, 38.0f), SFPMaterialRoleNeutralTonal, SFP_M3_RADIUS_TILE, self, @selector(onToggleAutoSpin), 0) retain];
    [box addSubview:_zoomBtn];
    [box addSubview:_spinBtn];

    [box addSubview:SFPMaterialMakeButton(@"Clear New Badges", CGRectMake(12.0f, 54.0f, btnW, 38.0f), SFPMaterialRoleSecondaryTonal, SFP_M3_RADIUS_TILE, self, @selector(onClearNewBadges), 0)];
    [box addSubview:SFPMaterialMakeButton(@"Clear Tutorials", CGRectMake(20.0f + btnW, 54.0f, btnW, 38.0f), SFPMaterialRoleSecondaryTonal, SFP_M3_RADIUS_TILE, self, @selector(onClearTutorials), 0)];

    [_casBtn release]; _casBtn = nil;
    if (isDev) {
        _casBtn = [SFPMaterialMakeButton(@"Dev CAS Unlock: OFF", CGRectMake(12.0f, 98.0f, innerW - 24.0f, 38.0f), SFPMaterialRoleVioletTonal, SFP_M3_RADIUS_TILE, self, @selector(onToggleCASUnlock), 0) retain];
        [box addSubview:_casBtn];
    }

    [card addSubview:box];
    [self refreshAddonUI];
    return y + cardH + 8.0f;
}

- (void)refreshAddonUI {
    NSUserDefaults *ud = [NSUserDefaults standardUserDefaults];
    BOOL bz = [ud boolForKey:kSFPQoLBuildZoomKey];
    BOOL sp = [ud boolForKey:kSFPQoLAutoSpinKey];
    BOOL cas = [ud boolForKey:kSFPQoLCasOwnedKey];
    if (_zoomBtn) {
        [_zoomBtn setTitle:(bz ? @"Build Zoom: ON" : @"Build Zoom: OFF") forState:UIControlStateNormal];
        SFPMaterialStyleButton(_zoomBtn, bz ? SFPMaterialRolePrimaryTonal : SFPMaterialRoleNeutralTonal, SFP_M3_RADIUS_TILE);
    }
    if (_spinBtn) {
        [_spinBtn setTitle:(sp ? @"Auto-Spin: ON" : @"Auto-Spin: OFF") forState:UIControlStateNormal];
        SFPMaterialStyleButton(_spinBtn, sp ? SFPMaterialRolePrimaryTonal : SFPMaterialRoleNeutralTonal, SFP_M3_RADIUS_TILE);
    }
    if (_casBtn) {
        [_casBtn setTitle:(cas ? @"Dev CAS Unlock: ON" : @"Dev CAS Unlock: OFF") forState:UIControlStateNormal];
        SFPMaterialStyleButton(_casBtn, cas ? SFPMaterialRoleVioletTonal : SFPMaterialRoleNeutralTonal, SFP_M3_RADIUS_TILE);
    }
}

- (void)onToggleBuildZoom {
    SFPAddonHost *h = _host ?: SFPQoLGetHost();
    if (!h || ![h isEngineBridgeReady]) {
        if (h) [h showToastOrAlertTitle:@"Addons Required" message:@"Install sfp-private-addons.deb first."];
        return;
    }
    NSUserDefaults *ud = [NSUserDefaults standardUserDefaults];
    BOOL next = ![ud boolForKey:kSFPQoLBuildZoomKey];
    if (next) {
        [h setEngineVar:@"Camera/iPhone/Max zoom build mode" value:95.0];
        [h setEngineVar:@"Camera/iPhone/Min zoom build mode" value:2.5];
        [h setEngineVar:@"Camera/iPad/Max zoom" value:95.0];
    } else {
        [h resetEngineVar:@"Camera/iPhone/Max zoom build mode"];
        [h resetEngineVar:@"Camera/iPhone/Min zoom build mode"];
        [h resetEngineVar:@"Camera/iPad/Max zoom"];
    }
    [ud setBool:next forKey:kSFPQoLBuildZoomKey];
    [ud synchronize];
    [self refreshAddonUI];
}

- (void)onToggleAutoSpin {
    SFPAddonHost *h = _host ?: SFPQoLGetHost();
    if (!h || ![h isEngineBridgeReady]) {
        if (h) [h showToastOrAlertTitle:@"Addons Required" message:@"Install sfp-private-addons.deb first."];
        return;
    }
    NSUserDefaults *ud = [NSUserDefaults standardUserDefaults];
    BOOL next = ![ud boolForKey:kSFPQoLAutoSpinKey];
    [h setEngineVar:@"Game/UI/Lucky Spin/Auto Spin" value:(next ? 1.0 : 0.0)];
    [ud setBool:next forKey:kSFPQoLAutoSpinKey];
    [ud synchronize];
    [self refreshAddonUI];
}

- (void)onClearNewBadges {
    SFPAddonHost *h = _host ?: SFPQoLGetHost();
    if (!h || ![h isEngineBridgeReady]) {
        if (h) [h showToastOrAlertTitle:@"Addons Required" message:@"Install sfp-private-addons.deb first."];
        return;
    }
    [h triggerEngineAction:@"Game/Badging/Build Mode/Clear New Items"];
    [h showToastOrAlertTitle:@"Build Mode" message:@"Cleared all New Item badges."];
}

- (void)onClearTutorials {
    SFPAddonHost *h = _host ?: SFPQoLGetHost();
    if (!h || ![h isEngineBridgeReady]) {
        if (h) [h showToastOrAlertTitle:@"Addons Required" message:@"Install sfp-private-addons.deb first."];
        return;
    }
    [h triggerEngineAction:@"Game/UI/Clear panel tutorials"];
    [h showToastOrAlertTitle:@"Tutorials" message:@"Cleared UI panel tutorial prompts."];
}

- (void)onToggleCASUnlock {
    SFPAddonHost *h = _host ?: SFPQoLGetHost();
    if (!h || ![h isDevUser]) {
        if (h) [h showToastOrAlertTitle:@"Dev Role Required" message:@"CAS Ownership Override requires Dev or Admin role."];
        return;
    }
    if (![h isEngineBridgeReady]) {
        [h showToastOrAlertTitle:@"Addons Required" message:@"Install sfp-private-addons.deb first."];
        return;
    }
    NSUserDefaults *ud = [NSUserDefaults standardUserDefaults];
    BOOL next = ![ud boolForKey:kSFPQoLCasOwnedKey];
    [h setEngineVar:@"Game/CAS/Ownership override" value:(next ? 1.0 : 0.0)];
    [ud setBool:next forKey:kSFPQoLCasOwnedKey];
    [ud synchronize];
    [self refreshAddonUI];
}

@end

__attribute__((constructor))
static void SFPBuildQoLPluginInitialize(void) {
    NSAutoreleasePool *pool = [[NSAutoreleasePool alloc] init];
    SFPBuildQoLPlugin *inst = [SFPBuildQoLPlugin shared];
    [[NSNotificationCenter defaultCenter] addObserver:inst
                                             selector:@selector(onCoreDidInit:)
                                                 name:kSFPPrivateCoreDidInitNotification
                                               object:nil];
    [inst attachIfReady:nil];
    [pool drain];
}
