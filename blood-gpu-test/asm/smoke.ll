source_filename = "blood_nvptx"
target datalayout = "e-i64:64-i128:128-v16:16-v32:32-n16:32:64"
target triple = "nvptx64-nvidia-cuda"

%S_6cc74d4dbb9b9260f36229561d3d77b1 = type { i64, i64, i64, i64, i32, i8 }
%S_248d5a6a380bcbebd570bf109b32be90 = type { i64 }
%S_dd379ed40278de5b8fd360f7e597fec2 = type { i64, i64 }
%S_7a2dcc5e2ef8ab0f4b6230eac38b09d0 = type { i64, i64 }
%S_90ec923382abf9d7ff6275f412c42ca6 = type { i64, i8, i8 }
%S_1d69585155d9c7ae4788a927d3864d4c = type { [1 x i64] }
%S_2f52fb823dc94438117ebaa902fb5c04 = type { [4 x i64] }
%S_3e05db4147c8f5b7ede4e3005c77282e = type { i64 }
%S_bdfddea2b039e79ed91d5ea0e3c8d0e6 = type { i32 }
%S_4ed3c8b4261684335e2b326af8b06f5f = type { i64, i64, i64, i64, i64, [0 x <64 x i8>] }
%S_81035781f46b638c54fdd6770065787b = type { [64 x i64], [0 x <16 x i8>] }
%S_a56a350cb5819bdc26bf65fd48c89bef = type { i64, i64, i64, i64, i64, i64, i64, i64, i64, i64 }
%S_c06678bacd624234fa70fdce17d97ad6 = type { i32 }
%S_253ce0a411ab73c653a9f77f97d4f497 = type { [128 x i64], [0 x <64 x i8>] }
%S_0c3468b336225f9de62bae2bb9533e5f = type { i64 }
%S_dd639469285944674a1bf4b7cde446fa = type { i64 }
%S_6fd571a3688b26a343a0a74b14daba62 = type { [12 x i64] }
%S_9eb514812b6795d203dbb26741963d52 = type { i32, i32, i64, i64, i64, i32, i32, i32, i16, i16 }
%S_2725a5dd77d314b9494037c401fa673b = type { i32, i32 }
%S_c5be99d1ac21b0967960d330a542b452 = type { i64, i64, i64, i64, i64, i64, i8, i8 }
%S_a8ab45527f642c00e908638d7228a3fe = type { [64 x i64] }
%S_d9a031d177486df4d0ffab771ef930fc = type { [4096 x i8] }
%S_6d8e569b81462da2aaac130180349a9f = type { [37 x i64] }
%S_0bb8e9578ec6b6f8d4459102cff5013b = type { [8 x i64] }
%E_e866839c39217537522df758ca3ca4c0 = type { i8, [1 x i64] }
%EV_e866839c39217537522df758ca3ca4c0_0 = type { {} }
%EV_e866839c39217537522df758ca3ca4c0_1 = type { %S_0c3468b336225f9de62bae2bb9533e5f }
%E_4a93c0f1b7182991d0d18482e2a85079 = type { i8, [1 x i64] }
%EV_4a93c0f1b7182991d0d18482e2a85079_0 = type { i8 }
%EV_4a93c0f1b7182991d0d18482e2a85079_1 = type { %S_0c3468b336225f9de62bae2bb9533e5f }
%E_0a4d793efd4b784c4ba30615701616ea = type { i8, [1 x i64] }
%EV_0a4d793efd4b784c4ba30615701616ea_0 = type { i64 }
%EV_0a4d793efd4b784c4ba30615701616ea_1 = type { %S_0c3468b336225f9de62bae2bb9533e5f }
%E_c6b627e87844fe80bc28dfc08847ff43 = type { i8, [1 x i64] }
%EV_c6b627e87844fe80bc28dfc08847ff43_1 = type { %S_248d5a6a380bcbebd570bf109b32be90 }
%E_12881578a29672e6ec7fb46dda7b5ef3 = type { i8, [1 x i64] }
%EV_12881578a29672e6ec7fb46dda7b5ef3_1 = type { i64 }
%E_cd93651080c364ddbced374b2d9e6078 = type { i8, [1 x i64] }
%EV_cd93651080c364ddbced374b2d9e6078_0 = type { i64 }
%EV_cd93651080c364ddbced374b2d9e6078_1 = type { i64 }
%E_e2bf7fa6fa880a9fcb83ac81d6ed0557 = type { i8, [2 x i64] }
%EV_e2bf7fa6fa880a9fcb83ac81d6ed0557_0 = type { i64 }
%EV_e2bf7fa6fa880a9fcb83ac81d6ed0557_1 = type { i64, i8 }
%EV_e2bf7fa6fa880a9fcb83ac81d6ed0557_3 = type { i64 }
%E_905f21b803d33be644f975c77037307a = type { i8, [1 x i64] }
%EV_905f21b803d33be644f975c77037307a_0 = type { i64 }
@__blood_dyn_smem = external addrspace(3) global [0 x i8], align 1024
declare { i32, i1 } @llvm.uadd.with.overflow.i32(i32, i32) nounwind readnone
declare double @llvm.sqrt.f64(double) nounwind readnone
declare double @llvm.fabs.f64(double) nounwind readnone
declare <2 x double> @llvm.fma.v2f64(<2 x double>, <2 x double>, <2 x double>) nounwind readnone
declare double @llvm.fma.f64(double, double, double) nounwind readnone
declare void @llvm.trap() noreturn nounwind
declare i32 @llvm.nvvm.read.ptx.sreg.tid.x() nounwind memory(none)
declare i32 @llvm.nvvm.read.ptx.sreg.ntid.x() nounwind memory(none)
declare i32 @llvm.nvvm.read.ptx.sreg.ctaid.x() nounwind memory(none)
declare void @llvm.nvvm.barrier0() convergent nounwind
define internal fastcc i8 @blood$b7be92f8a774b2248d31023282852647(i64 noundef %arg_0, i32 noundef %arg_1) alwaysinline #0 {
entry_alloca:
  %slot_0 = alloca %S_3e05db4147c8f5b7ede4e3005c77282e, align 8
  %slot_1 = alloca i32, align 4
  %slot_2 = alloca i32, align 4
  store i64 %arg_0, ptr %slot_0, align 8
  store i32 %arg_1, ptr %slot_1, align 4
  br label %bb_0
bb_0:
  %gpu_ctaid_x_0 = call i32 @llvm.nvvm.read.ptx.sreg.ctaid.x(), !range !2
  %gpu_ntid_x_0 = call i32 @llvm.nvvm.read.ptx.sreg.ntid.x(), !range !3
  %gpu_tid_x_0 = call i32 @llvm.nvvm.read.ptx.sreg.tid.x(), !range !4
  %gpu_gid_mul_0 = mul i32 %gpu_ctaid_x_0, %gpu_ntid_x_0
  %r_0 = add i32 %gpu_gid_mul_0, %gpu_tid_x_0
  store i32 %r_0, ptr %slot_2, align 4
  %r_1 = load i64, ptr %slot_0, align 8
  %r_2 = load i32, ptr %slot_2, align 4
  %r_3 = zext i32 %r_2 to i64
  %r_5 = mul nuw i64 %r_3, 4
  %r_6 = add i64 %r_1, %r_5
  %r_7 = load i32, ptr %slot_1, align 4
  %r_8 = load i32, ptr %slot_2, align 4
  %r_9 = add i32 %r_7, %r_8
  %gpu_p_2 = inttoptr i64 %r_6 to ptr addrspace(1)
  store i32 %r_9, ptr addrspace(1) %gpu_p_2, align 4
  ret i8 0
}
define internal fastcc i8 @blood$70451dc4f6870b1910673ad8a4725d9e(i64 noundef %arg_0, i64 noundef %arg_1) alwaysinline #0 {
entry_alloca:
  %slot_0 = alloca %S_3e05db4147c8f5b7ede4e3005c77282e, align 8
  %slot_1 = alloca %S_3e05db4147c8f5b7ede4e3005c77282e, align 8
  %slot_2 = alloca %S_bdfddea2b039e79ed91d5ea0e3c8d0e6, align 4
  %slot_3 = alloca i64, align 8
  %slot_4 = alloca i64, align 8
  %slot_5 = alloca double, align 8
  %slot_6 = alloca i64, align 8
  %slot_7 = alloca i64, align 8
  %slot_8 = alloca i64, align 8
  %slot_9 = alloca i64, align 8
  %slot_10 = alloca i64, align 8
  %slot_11 = alloca i64, align 8
  %slot_12 = alloca {}, align 1
  %slot_13 = alloca {}, align 1
  store i64 %arg_0, ptr %slot_0, align 8
  store i64 %arg_1, ptr %slot_1, align 8
  br label %bb_0
bb_0:
  %r_0 = ptrtoint ptr addrspace(3) @__blood_dyn_smem to i32
  store i32 %r_0, ptr %slot_2, align 4
  %r_2 = call i32 @llvm.nvvm.read.ptx.sreg.tid.x(), !range !4
  %r_3 = zext i32 %r_2 to i64
  store i64 %r_3, ptr %slot_3, align 8
  %r_4 = call i32 @llvm.nvvm.read.ptx.sreg.ctaid.x(), !range !2
  %r_5 = zext i32 %r_4 to i64
  store i64 %r_5, ptr %slot_4, align 8
  %r_6 = load i32, ptr %slot_2, align 4
  %r_8 = load i64, ptr %slot_3, align 8
  %r_9 = trunc i64 %r_8 to i32
  %r_10 = trunc i64 8 to i32
  %r_11 = mul i32 %r_9, %r_10
  %r_12 = add i32 %r_6, %r_11
  %r_13 = load i64, ptr %slot_0, align 8
  %r_15 = load i64, ptr %slot_4, align 8
  %r_16 = mul nuw i64 %r_15, 256
  %r_17 = load i64, ptr %slot_3, align 8
  %r_18 = add nuw i64 %r_16, %r_17
  %r_20 = mul nuw i64 %r_18, 8
  %r_21 = add i64 %r_13, %r_20
  %gpu_p_3 = inttoptr i64 %r_21 to ptr addrspace(1)
  %r_22 = load double, ptr addrspace(1) %gpu_p_3, align 8
  %gpu_p_4 = inttoptr i32 %r_12 to ptr addrspace(3)
  store double %r_22, ptr addrspace(3) %gpu_p_4, align 8
  call void @llvm.nvvm.barrier0() convergent nounwind
  %r_26 = load i64, ptr %slot_3, align 8
  %r_27 = icmp eq i64 %r_26, 0
  br i1 %r_27, label %bb_2, label %bb_3
bb_1:
  br label %bb_10
bb_2:
  %r_28 = bitcast i64 0 to double
  store double %r_28, ptr %slot_5, align 8
  store i64 0, ptr %slot_6, align 8
  store i64 256, ptr %slot_7, align 8
  %r_31 = load i64, ptr %slot_6, align 8
  store i64 %r_31, ptr %slot_8, align 8
  br label %bb_4
bb_3:
  br label %bb_1
bb_4:
  %r_32 = load i64, ptr %slot_8, align 8
  %r_33 = load i64, ptr %slot_7, align 8
  %r_34 = icmp ult i64 %r_32, %r_33
  br i1 %r_34, label %bb_5, label %bb_6
bb_5:
  %r_36 = load i64, ptr %slot_8, align 8
  %r_37 = add nuw i64 %r_36, 1
  store i64 %r_37, ptr %slot_9, align 8
  %r_39 = load i64, ptr %slot_8, align 8
  store i64 %r_39, ptr %slot_11, align 8
  %r_52 = load i64, ptr %slot_11, align 8
  store i64 %r_52, ptr %slot_10, align 8
  br label %bb_8
bb_6:
  br label %bb_9
bb_7:
  %r_38 = load i64, ptr %slot_9, align 8
  store i64 %r_38, ptr %slot_8, align 8
  br label %bb_4
bb_8:
  %r_40 = load i32, ptr %slot_2, align 4
  %r_42 = load i64, ptr %slot_10, align 8
  %r_43 = trunc i64 %r_42 to i32
  %r_44 = trunc i64 8 to i32
  %r_45 = mul nuw i32 %r_43, %r_44
  %r_46 = add i32 %r_40, %r_45
  %gpu_p_6 = inttoptr i32 %r_46 to ptr addrspace(3)
  %r_47 = load double, ptr addrspace(3) %gpu_p_6, align 8
  %r_48 = load double, ptr %slot_5, align 8
  %r_49 = fadd double %r_48, %r_47
  store double %r_49, ptr %slot_5, align 8
  br label %bb_7
bb_9:
  %r_55 = load i64, ptr %slot_1, align 8
  %r_57 = load i64, ptr %slot_4, align 8
  %r_58 = mul nuw i64 %r_57, 8
  %r_59 = add i64 %r_55, %r_58
  %r_60 = load double, ptr %slot_5, align 8
  %gpu_p_8 = inttoptr i64 %r_59 to ptr addrspace(1)
  store double %r_60, ptr addrspace(1) %gpu_p_8, align 8
  br label %bb_10
bb_10:
  ret i8 0
}
define internal fastcc i8 @blood$fd6b76e70f328a7f97f1d8b49f96dfc6(i64 noundef %arg_0, i32 noundef %arg_1) alwaysinline #0 {
entry_alloca:
  %slot_0 = alloca %S_3e05db4147c8f5b7ede4e3005c77282e, align 8
  %slot_1 = alloca i32, align 4
  %slot_2 = alloca i32, align 4
  store i64 %arg_0, ptr %slot_0, align 8
  store i32 %arg_1, ptr %slot_1, align 4
  br label %bb_0
bb_0:
  %gpu_ctaid_x_0 = call i32 @llvm.nvvm.read.ptx.sreg.ctaid.x(), !range !2
  %gpu_ntid_x_0 = call i32 @llvm.nvvm.read.ptx.sreg.ntid.x(), !range !3
  %gpu_tid_x_0 = call i32 @llvm.nvvm.read.ptx.sreg.tid.x(), !range !4
  %gpu_gid_mul_0 = mul i32 %gpu_ctaid_x_0, %gpu_ntid_x_0
  %r_0 = add i32 %gpu_gid_mul_0, %gpu_tid_x_0
  store i32 %r_0, ptr %slot_2, align 4
  %r_1 = load i64, ptr %slot_0, align 8
  %r_2 = load i32, ptr %slot_2, align 4
  %r_3 = zext i32 %r_2 to i64
  %r_5 = mul nuw i64 %r_3, 4
  %r_6 = add i64 %r_1, %r_5
  %r_7 = load i32, ptr %slot_1, align 4
  %r_8 = load i32, ptr %slot_2, align 4
  %ovp_2 = call { i32, i1 } @llvm.uadd.with.overflow.i32(i32 %r_7, i32 %r_8)
  %ovb_2 = extractvalue { i32, i1 } %ovp_2, 1
  br i1 %ovb_2, label %ov_trap_2, label %ov_ok_2, !prof !0
ov_trap_2:
  call void @llvm.trap()
  unreachable
ov_ok_2:
  %r_9 = extractvalue { i32, i1 } %ovp_2, 0
  %gpu_p_3 = inttoptr i64 %r_6 to ptr addrspace(1)
  store i32 %r_9, ptr addrspace(1) %gpu_p_3, align 4
  ret i8 0
}
define internal fastcc i8 @blood$872863afe8139c019fd594339540ddbc(i64 noundef %arg_0, i64 noundef %arg_1, i64 noundef %arg_2, i32 noundef %arg_3) alwaysinline #0 {
entry_alloca:
  %slot_0 = alloca %S_3e05db4147c8f5b7ede4e3005c77282e, align 8
  %slot_1 = alloca %S_3e05db4147c8f5b7ede4e3005c77282e, align 8
  %slot_2 = alloca %S_3e05db4147c8f5b7ede4e3005c77282e, align 8
  %slot_3 = alloca i32, align 4
  %slot_4 = alloca i32, align 4
  %slot_5 = alloca double, align 8
  %slot_6 = alloca double, align 8
  %slot_7 = alloca i64, align 8
  %slot_8 = alloca {}, align 1
  store i64 %arg_0, ptr %slot_0, align 8
  store i64 %arg_1, ptr %slot_1, align 8
  store i64 %arg_2, ptr %slot_2, align 8
  store i32 %arg_3, ptr %slot_3, align 4
  br label %bb_0
bb_0:
  %gpu_ctaid_x_0 = call i32 @llvm.nvvm.read.ptx.sreg.ctaid.x(), !range !2
  %gpu_ntid_x_0 = call i32 @llvm.nvvm.read.ptx.sreg.ntid.x(), !range !3
  %gpu_tid_x_0 = call i32 @llvm.nvvm.read.ptx.sreg.tid.x(), !range !4
  %gpu_gid_mul_0 = mul i32 %gpu_ctaid_x_0, %gpu_ntid_x_0
  %r_0 = add i32 %gpu_gid_mul_0, %gpu_tid_x_0
  store i32 %r_0, ptr %slot_4, align 4
  %r_1 = load i32, ptr %slot_4, align 4
  %r_2 = load i32, ptr %slot_3, align 4
  %r_3 = icmp ult i32 %r_1, %r_2
  br i1 %r_3, label %bb_2, label %bb_3
bb_1:
  br label %bb_6
bb_2:
  %r_4 = load i64, ptr %slot_0, align 8
  %r_5 = load i32, ptr %slot_4, align 4
  %r_6 = zext i32 %r_5 to i64
  %r_8 = mul nuw i64 %r_6, 8
  %r_9 = add i64 %r_4, %r_8
  %gpu_p_2 = inttoptr i64 %r_9 to ptr addrspace(1)
  %r_10 = load double, ptr addrspace(1) %gpu_p_2, align 8
  store double %r_10, ptr %slot_5, align 8
  %r_11 = load i64, ptr %slot_1, align 8
  %r_12 = load double, ptr %slot_5, align 8
  %r_13 = call double asm sideeffect "atom.global.add.f64 $0, [$1], $2;", "=d,l,d,~{memory}"(i64 %r_11, double %r_12)
  store double %r_13, ptr %slot_6, align 8
  br label %bb_4
bb_3:
  br label %bb_1
bb_4:
  %r_16 = load i64, ptr %slot_2, align 8
  %r_14 = load double, ptr %slot_5, align 8
  %r_15 = bitcast double %r_14 to i64
  %r_17 = call i64 asm sideeffect "atom.global.max.u64 $0, [$1], $2;", "=l,l,l,~{memory}"(i64 %r_16, i64 %r_15)
  store i64 %r_17, ptr %slot_7, align 8
  br label %bb_5
bb_5:
  br label %bb_6
bb_6:
  ret i8 0
}
define internal fastcc i8 @blood$0c5c1c6c7254a17c9c98ff136e9c92c4(i64 noundef %arg_0, i64 noundef %arg_1, i32 noundef %arg_2) alwaysinline #0 {
entry_alloca:
  %slot_0 = alloca %S_3e05db4147c8f5b7ede4e3005c77282e, align 8
  %slot_1 = alloca %S_3e05db4147c8f5b7ede4e3005c77282e, align 8
  %slot_2 = alloca i32, align 4
  %slot_3 = alloca i32, align 4
  %slot_4 = alloca double, align 8
  %slot_5 = alloca {}, align 1
  store i64 %arg_0, ptr %slot_0, align 8
  store i64 %arg_1, ptr %slot_1, align 8
  store i32 %arg_2, ptr %slot_2, align 4
  br label %bb_0
bb_0:
  %gpu_ctaid_x_0 = call i32 @llvm.nvvm.read.ptx.sreg.ctaid.x(), !range !2
  %gpu_ntid_x_0 = call i32 @llvm.nvvm.read.ptx.sreg.ntid.x(), !range !3
  %gpu_tid_x_0 = call i32 @llvm.nvvm.read.ptx.sreg.tid.x(), !range !4
  %gpu_gid_mul_0 = mul i32 %gpu_ctaid_x_0, %gpu_ntid_x_0
  %r_0 = add i32 %gpu_gid_mul_0, %gpu_tid_x_0
  store i32 %r_0, ptr %slot_3, align 4
  %r_1 = load i32, ptr %slot_3, align 4
  %r_2 = load i32, ptr %slot_2, align 4
  %r_3 = icmp ult i32 %r_1, %r_2
  br i1 %r_3, label %bb_2, label %bb_3
bb_1:
  br label %bb_4
bb_2:
  %r_4 = load i64, ptr %slot_0, align 8
  %r_5 = load i32, ptr %slot_3, align 4
  %r_6 = zext i32 %r_5 to i64
  %r_8 = mul nuw i64 %r_6, 8
  %r_9 = add i64 %r_4, %r_8
  %gpu_p_2 = inttoptr i64 %r_9 to ptr addrspace(1)
  %r_10 = load double, ptr addrspace(1) %gpu_p_2, align 8
  store double %r_10, ptr %slot_4, align 8
  %r_11 = load i64, ptr %slot_1, align 8
  %r_12 = load i32, ptr %slot_3, align 4
  %r_13 = zext i32 %r_12 to i64
  %r_15 = mul nuw i64 %r_13, 8
  %r_16 = add i64 %r_11, %r_15
  %r_17 = load double, ptr %slot_4, align 8
  %r_18 = call double @llvm.sqrt.f64(double %r_17)
  %r_19 = load double, ptr %slot_4, align 8
  %r_20 = call double @llvm.sqrt.f64(double %r_19)
  %r_21 = load double, ptr %slot_4, align 8
  %r_22 = fneg double %r_21
  %r_23 = call double @llvm.fabs.f64(double %r_22)
  %r_24 = call fastcc double @blood$b4c7b5384ed82bc09201a6a9b0e762ba(double %r_18, double %r_20, double %r_23)
  %gpu_p_4 = inttoptr i64 %r_16 to ptr addrspace(1)
  store double %r_24, ptr addrspace(1) %gpu_p_4, align 8
  br label %bb_4
bb_3:
  br label %bb_1
bb_4:
  ret i8 0
}
define internal fastcc i8 @blood$951b97a48c14f481b6651c9ad8baa6d5(double noundef %arg_0, i64 noundef %arg_1, i64 noundef %arg_2, i32 noundef %arg_3) alwaysinline #0 {
entry_alloca:
  %slot_0 = alloca double, align 8
  %slot_1 = alloca %S_3e05db4147c8f5b7ede4e3005c77282e, align 8
  %slot_2 = alloca %S_3e05db4147c8f5b7ede4e3005c77282e, align 8
  %slot_3 = alloca i32, align 4
  %slot_4 = alloca i32, align 4
  %slot_5 = alloca {}, align 1
  store double %arg_0, ptr %slot_0, align 8
  store i64 %arg_1, ptr %slot_1, align 8
  store i64 %arg_2, ptr %slot_2, align 8
  store i32 %arg_3, ptr %slot_3, align 4
  br label %bb_0
bb_0:
  %gpu_ctaid_x_0 = call i32 @llvm.nvvm.read.ptx.sreg.ctaid.x(), !range !2
  %gpu_ntid_x_0 = call i32 @llvm.nvvm.read.ptx.sreg.ntid.x(), !range !3
  %gpu_tid_x_0 = call i32 @llvm.nvvm.read.ptx.sreg.tid.x(), !range !4
  %gpu_gid_mul_0 = mul i32 %gpu_ctaid_x_0, %gpu_ntid_x_0
  %r_0 = add i32 %gpu_gid_mul_0, %gpu_tid_x_0
  store i32 %r_0, ptr %slot_4, align 4
  %r_1 = load i32, ptr %slot_4, align 4
  %r_2 = load i32, ptr %slot_3, align 4
  %r_3 = icmp ult i32 %r_1, %r_2
  br i1 %r_3, label %bb_2, label %bb_3
bb_1:
  br label %bb_4
bb_2:
  %r_4 = load i64, ptr %slot_2, align 8
  %r_5 = load i32, ptr %slot_4, align 4
  %r_6 = zext i32 %r_5 to i64
  %r_8 = mul nuw i64 %r_6, 8
  %r_9 = add i64 %r_4, %r_8
  %r_10 = load i64, ptr %slot_1, align 8
  %r_11 = load i32, ptr %slot_4, align 4
  %r_12 = zext i32 %r_11 to i64
  %r_14 = mul nuw i64 %r_12, 8
  %r_15 = add i64 %r_10, %r_14
  %gpu_p_3 = inttoptr i64 %r_15 to ptr addrspace(1)
  %r_16 = load double, ptr addrspace(1) %gpu_p_3, align 8
  %r_17 = load double, ptr %slot_0, align 8
  %r_18 = fmul double %r_17, %r_16
  %r_19 = load i64, ptr %slot_2, align 8
  %r_20 = load i32, ptr %slot_4, align 4
  %r_21 = zext i32 %r_20 to i64
  %r_23 = mul nuw i64 %r_21, 8
  %r_24 = add i64 %r_19, %r_23
  %gpu_p_5 = inttoptr i64 %r_24 to ptr addrspace(1)
  %r_25 = load double, ptr addrspace(1) %gpu_p_5, align 8
  %r_26 = fadd double %r_18, %r_25
  %gpu_p_6 = inttoptr i64 %r_9 to ptr addrspace(1)
  store double %r_26, ptr addrspace(1) %gpu_p_6, align 8
  br label %bb_4
bb_3:
  br label %bb_1
bb_4:
  ret i8 0
}
define internal fastcc double @blood$b4c7b5384ed82bc09201a6a9b0e762ba(double noundef %arg_0, double noundef %arg_1, double noundef %arg_2) inlinehint #0 {
entry_alloca:
  %slot_0 = alloca double, align 8
  %slot_1 = alloca double, align 8
  %slot_2 = alloca double, align 8
  %areg_1 = alloca [1 x <2 x double>], align 16
  %areg_3 = alloca [1 x <2 x double>], align 16
  %areg_5 = alloca [1 x <2 x double>], align 16
  %areg_6 = alloca [1 x <2 x double>], align 16
  store double %arg_0, ptr %slot_0, align 8
  store double %arg_1, ptr %slot_1, align 8
  store double %arg_2, ptr %slot_2, align 8
  br label %bb_0
bb_0:
  %r_0 = load double, ptr %slot_0, align 8
  %lns_i_0 = insertelement <2 x double> poison, double %r_0, i32 0
  %lns_v_0 = shufflevector <2 x double> %lns_i_0, <2 x double> poison, <2 x i32> zeroinitializer
  store <2 x double> %lns_v_0, ptr %areg_1, align 16
  %r_2 = load double, ptr %slot_1, align 8
  %lns_i_1 = insertelement <2 x double> poison, double %r_2, i32 0
  %lns_v_1 = shufflevector <2 x double> %lns_i_1, <2 x double> poison, <2 x i32> zeroinitializer
  store <2 x double> %lns_v_1, ptr %areg_3, align 16
  %r_4 = load double, ptr %slot_2, align 8
  %lns_i_2 = insertelement <2 x double> poison, double %r_4, i32 0
  %lns_v_2 = shufflevector <2 x double> %lns_i_2, <2 x double> poison, <2 x i32> zeroinitializer
  store <2 x double> %lns_v_2, ptr %areg_5, align 16
  %lfma_s_3 = call double @llvm.fma.f64(double %r_0, double %r_2, double %r_4)
  %lfma_i_3 = insertelement <2 x double> poison, double %lfma_s_3, i32 0
  %lfma_3 = shufflevector <2 x double> %lfma_i_3, <2 x double> poison, <2 x i32> zeroinitializer
  %rl_6_0_6 = select i1 true, <2 x double> %lfma_3, <2 x double> %lfma_3
  store <2 x double> %rl_6_0_6, ptr %areg_6, align 16
  %lnv_4 = load <2 x double>, ptr %areg_6, align 16
  %r_8 = extractelement <2 x double> %lnv_4, i64 0
  ret double %r_8
}
define ptx_kernel void @overflow_default(i64 %k_0, i32 %k_1) #10 {
entry:
  %_u = call fastcc i8 @blood$b7be92f8a774b2248d31023282852647(i64 %k_0, i32 %k_1) convergent
  ret void
}
define ptx_kernel void @block_sum(i64 %k_0, i64 %k_1) #11 {
entry:
  %_u = call fastcc i8 @blood$70451dc4f6870b1910673ad8a4725d9e(i64 %k_0, i64 %k_1) convergent
  ret void
}
define ptx_kernel void @overflow_trap(i64 %k_0, i32 %k_1) #12 {
entry:
  %_u = call fastcc i8 @blood$fd6b76e70f328a7f97f1d8b49f96dfc6(i64 %k_0, i32 %k_1) convergent
  ret void
}
define ptx_kernel void @atomics(i64 %k_0, i64 %k_1, i64 %k_2, i32 %k_3) #13 {
entry:
  %_u = call fastcc i8 @blood$872863afe8139c019fd594339540ddbc(i64 %k_0, i64 %k_1, i64 %k_2, i32 %k_3) convergent
  ret void
}
define ptx_kernel void @devmath(i64 %k_0, i64 %k_1, i32 %k_2) #14 {
entry:
  %_u = call fastcc i8 @blood$0c5c1c6c7254a17c9c98ff136e9c92c4(i64 %k_0, i64 %k_1, i32 %k_2) convergent
  ret void
}
define ptx_kernel void @saxpy(double %k_0, i64 %k_1, i64 %k_2, i32 %k_3) #15 {
entry:
  %_u = call fastcc i8 @blood$951b97a48c14f481b6651c9ad8baa6d5(double %k_0, i64 %k_1, i64 %k_2, i32 %k_3) convergent
  ret void
}
attributes #0 = { nounwind convergent }
attributes #10 = { nounwind convergent }
attributes #11 = { nounwind convergent }
attributes #12 = { nounwind convergent }
attributes #13 = { nounwind convergent }
attributes #14 = { nounwind convergent }
attributes #15 = { nounwind convergent }
!0 = !{!"branch_weights", i32 1, i32 10000}
!1 = !{!"branch_weights", i32 10000, i32 1}
!2 = !{i32 0, i32 2147483647}
!3 = !{i32 1, i32 1025}
!4 = !{i32 0, i32 1024}
